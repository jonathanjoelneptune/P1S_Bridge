"""Bounded project configuration writer. Never sends commands or executes G-code."""
from __future__ import annotations
import json, math, zipfile, tempfile, os, uuid
from pathlib import Path
from xml.etree import ElementTree as ET
from bridge_core import limited, info, files

# Conservative ranges for the established P1S 0.4 mm PLA workflow.
BOUNDS={
    "layer_height":(.08,.28), "initial_layer_print_height":(.12,.28),
    "initial_layer_speed":(5,40), "initial_layer_infill_speed":(5,50),
    "initial_layer_line_width":(.36,.60), "brim_width":(0,12),
    "brim_object_gap":(0,.30), "wall_loops":(1,6),
}
CHOICES={"brim_type":{"auto_brim","brim_ears","outer_only","inner_only","outer_and_inner","no_brim"}}
def stage_settings(root:Path, project_file:str, changes:dict, first_layer_sequence:list[int]|None=None):
    allowed={p.name:p for p in files(root) if p.name.lower().endswith(".3mf") and not p.name.lower().endswith(".gcode.3mf")}
    p=allowed.get(project_file)
    if not p:raise ValueError("Select an existing, explicitly shared unsliced 3MF by exact filename.")
    if not changes and first_layer_sequence is None:raise ValueError("No changes requested.")
    if any(k not in BOUNDS and k not in CHOICES for k in changes):raise ValueError("Unsupported setting. Only the listed bounded print-process fields are writable.")
    with zipfile.ZipFile(p) as src:
        names=src.namelist()
        if any(n.lower().endswith(".gcode") for n in names):raise ValueError("Save an unsliced project first. The bridge never modifies sliced jobs.")
        name="Metadata/project_settings.config"
        if name not in names:raise ValueError("Use a full project saved by Bambu Studio, not a geometry-only 3MF.")
        cfg=json.loads(limited(src,name))
        if not isinstance(cfg,dict) or "P1S" not in str(cfg.get("printer_settings_id",""))+str(cfg.get("printer_model","")):
            raise ValueError("Only saved Bambu P1S projects are supported.")
        nozzle=cfg.get("nozzle_diameter")
        if isinstance(nozzle,list):nozzle=nozzle[0] if nozzle else None
        try:correct=abs(float(nozzle)-0.4)<1e-6
        except (TypeError,ValueError):correct=False
        if not correct:raise ValueError("The saved project must specify a 0.4 mm nozzle.")
        before={};after={}
        for k,v in changes.items():
            if k not in cfg:raise ValueError(f"Saved project does not contain {k}; configure it in Studio first.")
            old=cfg[k]
            if isinstance(old,(list,dict,bool)) or old is None:raise ValueError(f"{k} is not a supported scalar setting.")
            if k in CHOICES:
                if not isinstance(v,str) or v not in CHOICES[k]:raise ValueError(f"Invalid {k}.")
                new=v
            else:
                if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not BOUNDS[k][0]<=v<=BOUNDS[k][1]:
                    raise ValueError(f"{k} must be between {BOUNDS[k][0]} and {BOUNDS[k][1]}.")
                if k=="wall_loops" and int(v)!=v:raise ValueError("wall_loops must be an integer.")
                new=str(v) if isinstance(old,str) else int(v) if k=="wall_loops" else v
            before[k]=old;cfg[k]=new;after[k]=new
        modelcfg="Metadata/model_settings.config"
        model_bytes=None;warnings=[]
        if modelcfg in names:
            doc=ET.fromstring(limited(src,modelcfg))
            for obj in doc.findall("object"):
                for m in obj.findall("metadata"):
                    if m.get("key") in changes:
                        warnings.append(f"Object {obj.get('id')} overrides {m.get('key')}; review this in Studio.")
            if first_layer_sequence is not None:
                slots=cfg.get("filament_colour")
                if not isinstance(slots,list) or len(slots)==0 or len(slots)>16 or any(type(x)!=int for x in first_layer_sequence) or sorted(first_layer_sequence)!=list(range(1,len(slots)+1)):
                    raise ValueError("Sequence must contain each saved logical filament slot exactly once.")
                plates=doc.findall("plate")
                if len(plates)!=1:raise ValueError("First-layer ordering is supported for single-plate projects only.")
                pnode=plates[0]
                m=pnode.find("metadata[@key='first_layer_print_sequence']")
                if m is None:m=ET.SubElement(pnode,"metadata",key="first_layer_print_sequence")
                before["first_layer_print_sequence"]=m.get("value")
                m.set("value"," ".join(map(str,first_layer_sequence)))
                after["first_layer_print_sequence"]=first_layer_sequence
                model_bytes=ET.tostring(doc,encoding="utf-8",xml_declaration=True)
        elif first_layer_sequence is not None:
            raise ValueError("Project has no plate settings; save a full project from Studio.")
        # New copy only, never overwrite. Keep generated work out of the Git repo.
        out=root/(p.stem[:90]+"_bridge_"+uuid.uuid4().hex[:8]+".3mf")
        with tempfile.NamedTemporaryFile(dir=root,suffix=".tmp",delete=False) as f:tmp=Path(f.name)
        try:
            with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED) as dst:
                for ent in src.infolist():
                    if ent.filename==name:dst.writestr(ent,json.dumps(cfg,ensure_ascii=False,indent=2))
                    elif ent.filename==modelcfg and model_bytes is not None:dst.writestr(ent,model_bytes)
                    else:
                        with src.open(ent) as r,dst.open(ent,"w") as w:
                            while chunk:=r.read(1024*1024):w.write(chunk)
            with zipfile.ZipFile(tmp) as z:
                if z.testzip() is not None:raise ValueError("Output validation failed.")
                assert json.loads(z.read(name))==cfg
            os.rename(tmp,out)
        finally:
            if tmp.exists():tmp.unlink()
    return {"source":p.name,"staged_project":info(out),"before":before,"after":after,"warnings":warnings,
            "note":"New unsliced copy only. Original is unchanged. Open and slice the staged project in Studio; no printer command was sent."}
