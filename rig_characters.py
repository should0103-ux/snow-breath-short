# ---------------------------------------------------------------- rigged characters
# A real character: parts joined into one mesh, bound to an armature, posed per frame.
def cyl_between(name, a, b, rad, m, env=None):
    d = b - a
    L = max(1e-4, d.length)
    o = cone(name, rad, rad, L, m, ((a + b) * 0.5), (0, 0, 0), 10, env)
    o.rotation_mode = 'QUATERNION'
    o.rotation_quaternion = d.to_track_quat('Z', 'Y')
    return o

RIGS = []

def rigged_person(name, loc, rotz, h=1.78, coat=0, env=None, phase=0.0):
    x, y, z = loc
    M = mat(f"Coat{name}", COATS[coat % len(COATS)], rough=0.88)
    parts = []
    def add(o):
        smooth(o); parts.append(o); return o
    add(cone(name+"_pelvis", h*0.10, h*0.115, h*0.16, M, (x, y, z+h*0.95), (0, 0, rotz), 12, env))
    add(cone(name+"_torso",  h*0.125, h*0.115, h*0.42, M, (x, y, z+h*1.20), (0, 0, rotz), 12, env))
    add(sphere(name+"_chest", h*0.115, M, (x, y, z+h*1.42), (1, 0.85, 0.6), 12, env))
    add(sphere(name+"_neck",  h*0.045, SKIN, (x, y, z+h*1.50), seg=10, env=env))
    add(sphere(name+"_head",  h*0.078, SKIN, (x, y, z+h*1.62), (0.92, 0.95, 1.06), 16, env))
    add(sphere(name+"_jaw",   h*0.045, SKIN, (x, y, z+h*1.575), (0.8, 0.7, 0.55), 10, env))
    R = Matrix.Rotation(rotz, 3, 'Z')
    joints = {}
    for s in (-1, 1):
        sh = Vector((x, y, z)) + R @ Vector((s*h*0.16, 0, h*1.40))
        el = Vector((x, y, z)) + R @ Vector((s*h*0.22, 0, h*1.15))
        wr = Vector((x, y, z)) + R @ Vector((s*h*0.26, 0, h*0.92))
        add(cyl_between(name+f"_up{s}", sh, el, h*0.036, M, env))
        add(cyl_between(name+f"_fo{s}", el, wr, h*0.030, M, env))
        add(sphere(name+f"_hand{s}", h*0.040, SKIN, wr, seg=8, env=env))
        hip = Vector((x, y, z)) + R @ Vector((s*h*0.055, 0, h*0.92))
        kn  = Vector((x, y, z)) + R @ Vector((s*h*0.062, 0, h*0.50))
        an  = Vector((x, y, z)) + R @ Vector((s*h*0.062, 0, h*0.08))
        add(cyl_between(name+f"_th{s}", hip, kn, h*0.052, M, env))
        add(cyl_between(name+f"_sn{s}", kn, an, h*0.040, M, env))
        add(cube(name+f"_ft{s}", (h*0.045, h*0.10, h*0.035), BOOT,
                 (an.x, an.y+h*0.02, z+h*0.035), (0, 0, rotz), env))
        joints[s] = (sh, el, wr, hip, kn, an)
    tgt = parts[0]
    with bpy.context.temp_override(active_object=tgt, selected_editable_objects=parts, selected_objects=parts):
        bpy.ops.object.join()
    tgt.name = name + "_mesh"
    arm = bpy.data.armatures.new(name + "_arm")
    rig = bpy.data.objects.new(name + "_rig", arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.edit_bones
    def mk(nm, hd, tl, par=None):
        b = eb.new(nm); b.head = Vector(hd); b.tail = Vector(tl)
        if par:
            b.parent = eb[par]; b.use_connect = False
        return b
    o = Vector((x, y, z))
    mk("hips",  o + Vector((0, 0, h*0.92)), o + Vector((0, 0, h*1.05)))
    mk("spine", o + Vector((0, 0, h*1.05)), o + Vector((0, 0, h*1.26)), "hips")
    mk("chest", o + Vector((0, 0, h*1.26)), o + Vector((0, 0, h*1.44)), "spine")
    mk("neck",  o + Vector((0, 0, h*1.44)), o + Vector((0, 0, h*1.54)), "chest")
    mk("head",  o + Vector((0, 0, h*1.54)), o + Vector((0, 0, h*1.74)), "neck")
    mk("jaw",   o + Vector((0, 0, h*1.60)), o + Vector((0, h*0.07, h*1.55)), "head")
    for s, tag in ((1, "L"), (-1, "R")):
        sh, el, wr, hip, kn, an = joints[s]
        mk("upperarm." + tag, sh, el, "chest")
        mk("forearm." + tag, el, wr, "upperarm." + tag)
        mk("thigh." + tag, hip, kn, "hips")
        mk("shin." + tag, kn, an, "thigh." + tag)
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in rig.pose.bones:
        pb.rotation_mode = 'XYZ'
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    tgt.select_set(True); rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    try:
        bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    except Exception as e:
        print("auto weights failed", name, e, flush=True)
        bpy.ops.object.parent_set(type='ARMATURE_NAME')
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    if env is not None:
        env.append(rig)
    RIGS.append(dict(rig=rig, phase=phase, base=rotz))
    return rig

def pose_char(t):
    """Breathing, weight shift, head turns and jaw, evaluated per frame so strided
    render chunks stay in sync without any keyframes."""
    for d in RIGS:
        rig = d["rig"]; ph = d["phase"]
        if rig.hide_render:
            continue
        pb = rig.pose.bones
        br = math.sin(t * 1.6 + ph)
        pb["spine"].rotation_euler = (0.018 * br, 0.0, 0.012 * math.sin(t * 0.7 + ph))
        pb["chest"].rotation_euler = (0.014 * br, 0.0, 0.0)
        pb["head"].rotation_euler = (0.05 * math.sin(t * 0.9 + ph * 2), 0.0, 0.16 * math.sin(t * 0.55 + ph))
        pb["jaw"].rotation_euler = (0.10 + 0.10 * math.sin(t * 2.2 + ph), 0.0, 0.0)
        sw = 0.05 * math.sin(t * 1.1 + ph)
        pb["upperarm.L"].rotation_euler = (0.10 * br, 0.0, -0.05 - sw)
        pb["upperarm.R"].rotation_euler = (0.10 * br, 0.0, 0.05 + sw)
        pb["forearm.L"].rotation_euler = (0.14 + 0.08 * br, 0.0, 0.0)
        pb["forearm.R"].rotation_euler = (0.14 + 0.08 * br, 0.0, 0.0)
