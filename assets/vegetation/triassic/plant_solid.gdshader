shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
// Opaque plant parts: trunks, limbs and horsetail stems.
#include "plant_common.gdshaderinc"
uniform sampler2D albedo_texture : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_texture : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float normal_scale = 1.0;
uniform float roughness = 0.9;
uniform vec3 cut_colour : source_color = vec3(0.47, 0.38, 0.28);

void vertex() {
	vec3 root = MODEL_MATRIX[3].xyz;
	vec3 world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	VERTEX = (inverse(MODEL_MATRIX) * vec4(world + sway(world, root, COLOR, TIME), 1.0)).xyz;
	v_height = world.y - root.y;
	v_ao = COLOR.a;
	v_tint = plant_tint(root, COLOR);
}

void fragment() {
	// Shadows stay, so the ground does not flicker when a tree fades.
	if (!IN_SHADOW_PASS && faded_out(FRAGCOORD.xy)) {
		discard;
	}
	ALBEDO = texture(albedo_texture, UV).rgb * v_tint * mix(0.45, 1.0, v_ao);
	NORMAL_MAP = texture(normal_texture, UV).rgb;
	NORMAL_MAP_DEPTH = normal_scale;
	ROUGHNESS = roughness;
	SPECULAR = 0.25;
	AO = v_ao;
	AO_LIGHT_AFFECT = 0.35;
	// Looking into a cut trunk shows its inside; paint that as the flat face of the cut.
	if (fade > 0.0 && !FRONT_FACING) {
		ALBEDO = cut_colour;
		NORMAL_MAP_DEPTH = 0.0;
		NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
		AO = 1.0;
	}
}
