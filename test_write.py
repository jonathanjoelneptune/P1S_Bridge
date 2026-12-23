import unittest, tempfile, zipfile, json
from pathlib import Path
from bridge_write import stage_settings
class TestWrite(unittest.TestCase):
 def test_staged_copy(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); source=root/'project.3mf'
   with zipfile.ZipFile(source,'w') as z:
    z.writestr('Metadata/project_settings.config',json.dumps({'printer_model':'P1S','nozzle_diameter':['0.4'],'layer_height':'0.20','brim_width':'5','filament_colour':['#fff','#000']}))
    z.writestr('Metadata/model_settings.config','<config><plate><metadata key="plater_id" value="1"/></plate></config>')
    z.writestr('3D/3dmodel.model','geometry unchanged')
   original=source.read_bytes()
   r=stage_settings(root,source.name,{'layer_height':.16,'brim_width':3},[2,1])
   self.assertEqual(source.read_bytes(),original)
   with zipfile.ZipFile(root/r['staged_project']['filename']) as z:
    self.assertEqual(z.read('3D/3dmodel.model'),b'geometry unchanged')
    self.assertEqual(json.loads(z.read('Metadata/project_settings.config'))['layer_height'],'0.16')
    self.assertIn(b'2 1',z.read('Metadata/model_settings.config'))
   for change in ({'nozzle_temperature':300},{'initial_layer_speed':500}):
    with self.assertRaises(ValueError):stage_settings(root,source.name,change)
   with self.assertRaises(ValueError):stage_settings(root,'../project.3mf',{'brim_width':3})
   with self.assertRaises(ValueError):stage_settings(root,source.name,{},[1,1])
if __name__=='__main__':unittest.main()
