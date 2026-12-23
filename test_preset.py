import unittest,tempfile,json,zipfile
from pathlib import Path
from bridge_preset import stage_preset,list_presets,RECIPE

class PresetTests(unittest.TestCase):
    def test_derive_and_preserve(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); native=root/"Actual.json"; project=root/"project.3mf"
            cfg={"from":"User","name":"Actual","inherits":"0.20mm Standard @BBL X1C",
                 "version":"2.9.1.0","print_settings_id":"Actual","setting_id":"oldcloud",
                 "layer_height":"0.2","wall_loops":"3"}
            native.write_text(json.dumps(cfg)); original=native.read_bytes()
            changes=json.loads(RECIPE.read_text())["changes"]
            settings={k:str(v) for k,v in changes.items()}
            settings.update(printer_model="P1S",nozzle_diameter=["0.4"],print_settings_id="Actual")
            with zipfile.ZipFile(project,"w") as z:
                z.writestr("Metadata/project_settings.config",json.dumps(settings))
            self.assertEqual(list_presets(root)[0]["name"],"Actual")
            outcome=stage_preset(root,native.name,project.name)
            generated=json.loads((root/outcome["staged_preset"]["filename"]).read_text())
            self.assertEqual(native.read_bytes(),original)
            self.assertEqual(generated["inherits"],cfg["inherits"])
            self.assertEqual(generated["wall_loops"],"3")
            self.assertNotIn("setting_id",generated)
            self.assertEqual(generated["initial_layer_speed"],"15")
            self.assertEqual(generated["print_settings_id"],generated["name"])
            self.assertNotEqual(generated["name"],cfg["name"])
            with self.assertRaises(ValueError):stage_preset(root,"../Actual.json",project.name)
            settings["printer_model"]="X1C"
            with zipfile.ZipFile(project,"w") as z:z.writestr("Metadata/project_settings.config",json.dumps(settings))
            with self.assertRaises(ValueError):stage_preset(root,native.name,project.name)
