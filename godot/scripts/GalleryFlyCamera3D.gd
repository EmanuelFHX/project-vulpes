extends FlyCamera3D
class_name GalleryFlyCamera3D

## Give the gallery camera a downward default pitch so nearby assets stay framed.
func _ready() -> void:
	_pitch = -0.43
	super._ready()
