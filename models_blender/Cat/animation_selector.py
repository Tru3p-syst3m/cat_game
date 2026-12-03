import bpy

PARTS = ("Cat_Body", "Cat_Head", "Ear_Left", "Ear_Right", "Hand_Left", "Hand_Right")


def activate_nla_anim(anim_name):
    """Включает выбранный NLA-трек на всех деталях котика, отключая остальные."""
    found = False
    max_frame = 1
    
    for name in PARTS:
        obj = bpy.data.objects.get(name)
        if not obj or not obj.animation_data:
            continue
        
        ad = obj.animation_data
        ad.action = None  # Очищаем активный экшен
        
        for track in ad.nla_tracks:
            if track.name == anim_name:
                track.mute = False
                found = True
                for strip in track.strips:
                    # Фикс Blender 4.4+ (Slotted Actions): принудительно назначаем слот
                    if hasattr(strip, "action_slot") and strip.action_slot is None and strip.action:
                        if hasattr(strip.action, "slots") and len(strip.action.slots) > 0:
                            strip.action_slot = strip.action.slots[0]
                    
                    if strip.frame_end > max_frame:
                        max_frame = int(strip.frame_end)
            else:
                track.mute = True
                
    if found:
        bpy.context.scene.frame_start = 1
        bpy.context.scene.frame_end = max_frame
        bpy.context.scene.frame_set(1)
    else:
        print(f"ВНИМАНИЕ: Трек '{anim_name}' не найден.")
        
    return found


class CAT_OT_PlayAnim(bpy.types.Operator):
    bl_idname = "cat.play_anim"
    bl_label = "Включить анимацию"
    bl_options = {'REGISTER', 'UNDO'}
    
    anim_name: bpy.props.StringProperty()

    def execute(self, context):
        if activate_nla_anim(self.anim_name):
            return {'FINISHED'}
        self.report({'WARNING'}, f"Анимация '{self.anim_name}' не найдена")
        return {'CANCELLED'}


class CAT_PT_AnimPanel(bpy.types.Panel):
    bl_label = "Анимации Котика"
    bl_idname = "CAT_PT_anim_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Котик'

    def draw(self, context):
        layout = self.layout
        body = bpy.data.objects.get("Cat_Body")
        
        if not body or not body.animation_data or not body.animation_data.nla_tracks:
            layout.label(text="Нет анимаций")
            return
            
        for track in body.animation_data.nla_tracks:
            row = layout.row()
            icon = 'PLAY' if not track.mute else 'RADIOBUT_OFF'
            op = row.operator("cat.play_anim", text=track.name, icon=icon, depress=not track.mute)
            op.anim_name = track.name


classes = (CAT_OT_PlayAnim, CAT_PT_AnimPanel)


def register():
    for cls in classes:
        try:
            bpy.utils.register_class(cls)
        except ValueError:
            pass  # Уже зарегистрирован


def unregister():
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except (ValueError, RuntimeError):
            pass


if __name__ == "__main__":
    register()