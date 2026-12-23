"""Read-only analysis of explicitly shared local files. Never executes G-code."""
from __future__ import annotations
import json, math, re, zipfile
from pathlib import Path
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

SETTINGS = frozenset("""printer_model printer_settings_id print_settings_id filament_settings_id filament_type filament_colour
nozzle_diameter layer_height initial_layer_print_height initial_layer_height initial_layer_speed initial_layer_infill_speed initial_layer_line_width
initial_layer_acceleration wall_loops top_shell_layers bottom_shell_layers sparse_infill_density
brim_type brim_width brim_object_gap enable_prime_tower prime_tower_brim_width
curr_bed_type hot_plate_temp hot_plate_temp_initial_layer cool_plate_temp cool_plate_temp_initial_layer
textured_plate_temp textured_plate_temp_initial_layer nozzle_temperature nozzle_temperature_initial_layer
close_fan_the_first_x_layers additional_cooling_fan_speed fan_min_speed fan_max_speed
enable_support support_type print_sequence first_layer_print_sequence other_layers_print_sequence
elefant_foot_compensation elephant_foot_compensation wall_generator enable_overhang_speed""".split())
MAX_CONFIG = 4*1024*1024
MAX_GCODE = 40*1024*1024
MAX_IMAGE = 5*1024*1024
NS={'m':'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'}
IDENTITY=(1.,0.,0.,0.,1.,0.,0.,0.,1.,0.,0.,0.)

def timestamp(sec): return datetime.fromtimestamp(sec, timezone.utc).isoformat()
def files(folder):
    root=Path(folder).resolve()
    if not root.is_dir(): return []
    return sorted((p for p in root.iterdir() if p.is_file() and not p.is_symlink()
      and p.resolve().parent==root and p.name.lower().endswith(('.3mf','.gcode'))),
      key=lambda p:p.stat().st_mtime,reverse=True)
def info(p): return {"filename":p.name,"bytes":p.stat().st_size,"modified_utc":timestamp(p.stat().st_mtime)}
def limited(z,name,max_bytes=MAX_CONFIG):
    ent=z.getinfo(name)
    if ent.file_size>max_bytes: raise ValueError("Export entry exceeds size limit.")
    with z.open(ent) as f:
        data=f.read(max_bytes+1)
    if len(data)>max_bytes: raise ValueError("Export entry exceeds size limit.")
    return data
def safe_setting(v):
    if isinstance(v,(str,int,float,bool)) or v is None:
        return v[:240] if isinstance(v,str) else v
    if isinstance(v,list):return [safe_setting(x) for x in v[:16] if isinstance(x,(str,int,float,bool)) or x is None]
    return None
def matrix(s):
    if not s:return IDENTITY
    a=tuple(map(float,s.split()))
    if len(a)!=12 or not all(math.isfinite(x) for x in a):raise ValueError("Invalid mesh transform")
    return a
def transform(v,t):
    x,y,z=v
    return (x*t[0]+y*t[3]+z*t[6]+t[9],x*t[1]+y*t[4]+z*t[7]+t[10],x*t[2]+y*t[5]+z*t[8]+t[11])
def model_bounds(z):
    """Traverse assembly transforms, including standard Bambu external 3MF mesh files."""
    root='3D/3dmodel.model'; all_models={}; parts=[]
    def get(name):
        if name not in all_models:
            r=ET.fromstring(limited(z,name,24*1024*1024))
            all_models[name]=(r,{o.get('id'):o for o in r.findall('m:resources/m:object',NS)})
        return all_models[name]
    def walk(name,oid,chain,depth):
        if depth>12 or len(parts)>250:raise ValueError("Assembly exceeds size limits")
        r,objects=get(name);o=objects[oid]
        v=o.findall('m:mesh/m:vertices/m:vertex',NS)
        if v:
            lo=[float('inf')]*3;hi=[-float('inf')]*3;bed=0
            for i in v:
                pt=tuple(float(i.get(k)) for k in ('x','y','z'))
                for t in chain:pt=transform(pt,t)
                for j,n in enumerate(pt):lo[j]=min(lo[j],n);hi[j]=max(hi[j],n)
                bed+=abs(pt[2])<=0.001
            parts.append({"object_id":oid,"name":o.get('name') or oid,"file":name,
                          "min_xyz_mm":[round(x,3) for x in lo],"max_xyz_mm":[round(x,3) for x in hi],
                          "vertices_at_z0":bed})
        for c in o.findall('m:components/m:component',NS):
            ref=next((v for k,v in c.attrib.items() if k.rsplit('}',1)[-1]=='path'),name).lstrip('/')
            walk(ref,c.get('objectid'),[matrix(c.get('transform'))]+chain,depth+1)
    r,_=get(root)
    for i in r.findall('m:build/m:item',NS):
        walk(root,i.get('objectid'),[matrix(i.get('transform'))],0)
    return parts
def inspect_project(p):
    out=info(p)
    with zipfile.ZipFile(p) as z:
        names=set(z.namelist())
        out["has_saved_process"]="Metadata/project_settings.config" in names
        if out["has_saved_process"]:
            c=json.loads(limited(z,"Metadata/project_settings.config"))
            out["saved_settings"]={k:safe_setting(v) for k,v in c.items() if k in SETTINGS}
        if "Metadata/model_settings.config" in names:
            root=ET.fromstring(limited(z,"Metadata/model_settings.config"))
            def md(x,keys):
                return {i.get('key'):safe_setting(i.get('value')) for i in x.findall('metadata') if i.get('key') in keys}
            out["object_overrides"]=[{"id":o.get('id'),**md(o,SETTINGS|{'name','extruder'}),
               "parts":[{"id":x.get('id'),**md(x,{'name','extruder'}|SETTINGS)} for x in o.findall('part')]} for o in root.findall('object')][:100]
            out["plate_overrides"]=[md(p,SETTINGS|{'plater_id'}) for p in root.findall('plate')][:20]
        if "3D/3dmodel.model" in names:
            try:out["mesh_bounds"]=model_bounds(z)
            except (ValueError,KeyError,ET.ParseError) as e:out["mesh_bounds_note"]=str(e)[:160]
        out["has_sliced_gcode"]=any(x.lower().endswith('.gcode') for x in names)
    return out

# First layer is identified only from explicit slicer layer markers, not startup purge moves.
NUMBERED=re.compile(r'^;\s*layer num/total_layer_count\s*:\s*(\d+)',re.I)
LAYER0=re.compile(r'^;\s*LAYER\s*:\s*(\d+)',re.I)
MARKER=re.compile(r'^;\s*(?:CHANGE_LAYER|LAYER_CHANGE)\s*$',re.I)
FEATURE=re.compile(r'^;\s*(?:FEATURE|TYPE)\s*:\s*(.*)$',re.I)
TOOL=re.compile(r'^T(\d+)\s*(?:;.*)?$')
NUM=re.compile(r'([A-Z])([-+]?(?:\d+(?:\.\d*)?|\.\d+))',re.I)
def inspect_gcode(lines):
    # Explicit numbered markers take precedence over generic marker comments.
    first_numbered=any(NUMBERED.match(l) or LAYER0.match(l) for l in lines)
    current_tool=None;layer=0;found=False;feature="unknown";absolute_e=True;e=0.;x=y=z=0.
    stage=[];last=None;switches=[];z_values=set();features={};seen_xy=0
    for raw in lines:
        l=raw.strip()
        match=NUMBERED.match(l) or LAYER0.match(l)
        if match:
            layer=int(match.group(1))+(1 if LAYER0.match(l) else 0)
            found=True
        elif not first_numbered and MARKER.match(l):
            layer+=1;found=True
        if found and layer>1:break
        f=FEATURE.match(l)
        if f:feature=f.group(1)[:80]
        t=TOOL.match(l)
        if t:
            current_tool=int(t.group(1))
            if layer==1:switches.append(current_tool)
            continue
        code=l.split(';',1)[0].strip()
        if not code:continue
        op=code.split()[0]
        a={k.upper():float(v) for k,v in NUM.findall(code[len(op):])}
        if op=='M82':absolute_e=True
        elif op=='M83':absolute_e=False
        elif op=='G92':
            if 'E' in a:e=a['E']
            if 'X' in a:x=a['X']
            if 'Y' in a:y=a['Y']
            if 'Z' in a:z=a['Z']
        elif op in ('G0','G1','G2','G3'):
            nx,ny=a.get('X',x),a.get('Y',y); z=a.get('Z',z)
            de=(a['E']-e if absolute_e else a['E']) if 'E' in a else 0
            if 'E' in a:e=a['E'] if absolute_e else e+a['E']
            if layer==1 and de>1e-6 and (abs(nx-x)+abs(ny-y)>1e-6):
                seen_xy+=1;z_values.add(round(z,3))
                key=(current_tool,feature)
                if key!=last:
                    stage.append({"tool_index":current_tool,"filament_slot":None if current_tool is None else current_tool+1,
                                   "feature":feature,"segments":0,"xy_bounds_mm":[round(min(x,nx),2),round(min(y,ny),2),round(max(x,nx),2),round(max(y,ny),2)]})
                    last=key
                d=stage[-1];d["segments"]+=1
                b=d["xy_bounds_mm"];d["xy_bounds_mm"]=[min(b[0],round(min(x,nx),2)),min(b[1],round(min(y,ny),2)),max(b[2],round(max(x,nx),2)),max(b[3],round(max(y,ny),2))]
                features[feature]=features.get(feature,0)+1
            x,y=nx,ny
    return {"first_layer_marker_found":found,"first_layer_extrusion_segments":seen_xy,
      "first_layer_z_mm":sorted(z_values),"tool_changes_in_first_layer":switches[:100],
      "extrusion_sequence":stage[:100],"sequence_truncated":len(stage)>100,
      "features":features,"note":"Tool indices are zero-based slicer indices, not physical AMS tray mappings. Bounds include prime tower. G-code is planned motion, not proof of actual adhesion."}
def inspect_slice(p):
    out=info(p)
    if p.name.lower().endswith('.gcode'):
        if p.stat().st_size>MAX_GCODE:raise ValueError("G-code exceeds size limit")
        out["plates"]=[{"entry":p.name,**inspect_gcode(p.read_text(errors='replace').splitlines())}]
    else:
        with zipfile.ZipFile(p) as z:
            entries=[x for x in z.namelist() if x.lower().endswith('.gcode')][:8]
            out["plates"]=[{"entry":x,**inspect_gcode(limited(z,x,MAX_GCODE).decode(errors='replace').splitlines())} for x in entries]
    return out

def latest_project(folder):
    for p in files(folder):
        if p.name.lower().endswith('.3mf'):return p
    return None
def latest_slice(folder):
    for p in files(folder):
        if p.name.lower().endswith('.gcode'):return p
        try:
            with zipfile.ZipFile(p) as z:
                if any(n.lower().endswith('.gcode') for n in z.namelist()):return p
        except zipfile.BadZipFile:continue
    return None
def embedded_preview(p):
    """Return only a plate thumbnail from the explicitly shared project."""
    with zipfile.ZipFile(p) as z:
        candidates=[x for x in z.namelist() if re.fullmatch(r'Metadata/(?:plate|top|pick|thumbnail)[_\-\w]*\.png',x,re.I)]
        candidates.sort(key=lambda n:(not n.lower().startswith('metadata/plate_'),n))
        for n in candidates:
            try:return limited(z,n,MAX_IMAGE)
            except ValueError:continue
    return None
