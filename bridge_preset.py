"""Stage a new native user process preset from explicitly shared Studio files."""
from __future__ import annotations
import json, uuid
from pathlib import Path
from bridge_core import MAX_CONFIG, info, inspect_project, files
from bridge_write import BOUNDS, CHOICES

RECIPE = Path(__file__).resolve().parent/"profiles"/"daydream_p1s_0p20_recipe.json"

def load_profile(p):
    if p.stat().st_size>MAX_CONFIG:raise ValueError("Preset exceeds size limit.")
    cfg=json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(cfg,dict) or cfg.get("from")!="User" or not all(isinstance(cfg.get(k),str) and cfg[k] for k in ("name","inherits","version")):
        raise ValueError("Expected a Bambu Studio native User process preset.")
    if not isinstance(cfg.get("print_settings_id"),str) or not cfg["print_settings_id"]:
        raise ValueError("Expected a native process preset, not a printer or filament preset.")
    return cfg

def profile_files(root):
    root=root.resolve()
    for p in sorted(root.glob("*.json")):
        if p.is_file() and not p.is_symlink() and p.resolve().parent==root:
            try:yield p,load_profile(p)
            except (ValueError,OSError,UnicodeError):continue

def list_presets(root):
    return [{"filename":p.name,"name":c["name"],"inherits":c["inherits"],"version":c["version"]} for p,c in profile_files(root)]

def stage_preset(root, preset_file, project_file):
    matches={p.name:(p,c) for p,c in profile_files(root)}
    if preset_file not in matches:raise ValueError("Copy an actual saved User process preset JSON into Shared; choose the exact filename.")
    p,cfg=matches[preset_file]
    projects={f.name:f for f in files(root) if f.suffix.lower()==".3mf" and not f.name.lower().endswith(".gcode.3mf")}
    if project_file not in projects:raise ValueError("Save a full unsliced project using this preset to Shared first.")
    project=inspect_project(projects[project_file])
    saved=project.get("saved_settings",{})
    if project.get("has_sliced_gcode") or not project.get("has_saved_process"):raise ValueError("Use a full unsliced project saved in Studio.")
    if "P1S" not in str(saved.get("printer_model",""))+str(saved.get("printer_settings_id","")):raise ValueError("Project must use P1S.")
    nozzle=saved.get("nozzle_diameter")
    if isinstance(nozzle,list):nozzle=nozzle[0] if nozzle else None
    try:ok=float(nozzle)==.4
    except (TypeError,ValueError):ok=False
    if not ok:raise ValueError("Project must use a 0.4 mm nozzle.")
    if saved.get("print_settings_id") not in (cfg["name"],cfg["print_settings_id"]):raise ValueError("Project must use the chosen native preset. Select it in Studio and save again.")
    recipe=json.loads(RECIPE.read_text(encoding="utf-8"))
    changes=recipe["changes"]
    result=dict(cfg)
    for key,val in changes.items():
        if key not in saved:raise ValueError(f"Saved project lacks {key}; verify Studio supports it.")
        if key in CHOICES:
            if val not in CHOICES[key]:raise ValueError("Invalid recipe setting.")
        elif key not in BOUNDS or not BOUNDS[key][0]<=val<=BOUNDS[key][1]:raise ValueError("Recipe setting outside bounds.")
        old=cfg.get(key,saved[key])
        if isinstance(old,(list,dict,bool)) or old is None:raise ValueError(f"Unsupported setting shape: {key}")
        result[key]=str(val) if isinstance(old,str) else val
    name=recipe["name"]+" "+uuid.uuid4().hex[:6]
    result["name"]=result["print_settings_id"]=name
    # Never reuse cloud identity/sync metadata. No account information is returned.
    for key in ("setting_id","user_id","sync_info","base_id","updated_time","update_time"):
        result.pop(key,None)
    out=root/(name+".json")
    with out.open("x",encoding="utf-8") as f:json.dump(result,f,ensure_ascii=False,indent=2)
    return {"source":p.name,"staged_preset":info(out),"changes":changes,
            "note":"New native-format candidate; import via File > Import > Import Configs and select it in Studio. Original unchanged. Verify settings and slice before printing."}
