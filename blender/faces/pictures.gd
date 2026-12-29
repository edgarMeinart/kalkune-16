## Writes the textures of the unpacked body files as PNG: Blender reads no KTX2.
## godot --headless --path <any project> --script <this file> -- <directory with check_m.glb and check_f.glb>
extends SceneTree


func _init() -> void:
	var folder := OS.get_cmdline_user_args()[0]
	for body: String in ["m", "f"]:
		var state := GLTFState.new()
		if GLTFDocument.new().append_from_file("%s/check_%s.glb" % [folder, body], state) != OK:
			quit(1)
			return
		var colours := {}
		for m: Dictionary in state.json.materials:
			colours[int(state.json.textures[m.pbrMetallicRoughness.baseColorTexture.index].extensions.KHR_texture_basisu.source)] = true
		for i in state.get_images().size():
			var image := state.get_images()[i].get_image()
			if image.is_compressed():
				image.decompress()
			if colours.has(i):          # the engine gives the colours of an sRGB texture as linear ones
				image.linear_to_srgb()
			image.save_png("%s/%s_%d.png" % [folder, body, i])
	quit()
