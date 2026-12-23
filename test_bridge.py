import io, json, tempfile, unittest, zipfile
from pathlib import Path
import bridge_core as c
class Tests(unittest.TestCase):
    def test_layer_order(self):
        s="""T4
G1 X5 Y5 E50
; CHANGE_LAYER
; layer num/total_layer_count: 1/5
M83
G1 Z0.20
T1
; FEATURE: Brim
G1 X10 Y10 E0.3
G1 X75 Y10 E0.3
; FEATURE: Outer wall
G1 X75 Y150 E0.3
T0
; FEATURE: Bottom surface
G1 X50 Y40 E0.3
; CHANGE_LAYER
; layer num/total_layer_count: 2/5
T3
G1 X80 Y80 E0.4
"""
        r=c.inspect_gcode(s.splitlines())
        self.assertEqual(r['tool_changes_in_first_layer'],[1,0])
        self.assertEqual(r['extrusion_sequence'][0]['filament_slot'],2)
        self.assertEqual(r['extrusion_sequence'][0]['feature'],'Brim')
        self.assertEqual(r['first_layer_extrusion_segments'],4)
        self.assertEqual(r['first_layer_z_mm'],[.2])
    def test_unknown_layer(self):
        self.assertFalse(c.inspect_gcode(["M83","T1","G1 X5 Y5 E0.3"])["first_layer_marker_found"])
    def test_project(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'example.3mf'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('Metadata/project_settings.config',json.dumps({'layer_height':'0.16','brim_width':8,'access_token':'SHOULD NOT APPEAR'}))
                z.writestr('Metadata/model_settings.config','<config><object id="9"><metadata key="brim_width" value="8"/><part id="2"><metadata key="extruder" value="2"/></part></object><plate><metadata key="first_layer_print_sequence" value="2 1 3"/></plate></config>')
                z.writestr('3D/3dmodel.model','<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources><object id="9"><components><component objectid="2" transform="1 0 0 0 1 0 0 0 1 0 0 .32"/></components></object><object id="2" name="Frame"><mesh><vertices><vertex x="0" y="0" z="0"/><vertex x="2" y="3" z="1"/></vertices></mesh></object></resources><build><item objectid="9" transform="1 0 0 0 1 0 0 0 1 10 20 0"/></build></model>')
                z.writestr('Metadata/plate_1.gcode',';CHANGE_LAYER\nT1\nM83\nG1 Z0.2\nG1 X5 Y5 E0.5\n;CHANGE_LAYER\n')
            a=c.inspect_project(p);b=c.inspect_slice(p)
            self.assertEqual(a['saved_settings'],{'layer_height':'0.16','brim_width':8})
            self.assertEqual(a['mesh_bounds'][0]['min_xyz_mm'],[10,20,.32])
            self.assertEqual(a['mesh_bounds'][0]['vertices_at_z0'],0)
            self.assertEqual(a['plate_overrides'][0]['first_layer_print_sequence'],'2 1 3')
            self.assertEqual(b['plates'][0]['first_layer_extrusion_segments'],1)
            self.assertEqual(c.latest_slice(d),p)
            self.assertEqual(c.latest_project(d),p)
    def test_empty_share(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(c.files(d),[])
            self.assertIsNone(c.latest_slice(d))
if __name__=='__main__': unittest.main()
