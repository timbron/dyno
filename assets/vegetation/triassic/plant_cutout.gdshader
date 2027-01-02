shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx, alpha_to_coverage;
// Foliage cards. Godot 4.7 cannot keep cut-out coverage in mip-maps, so alpha is raised with
// mip level here; otherwise leaves thin out as the camera zooms away.
#include "plant_common.gdshaderinc"
uniform sampler2D albedo_texture : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_texture : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float normal_scale = 0.8;
uniform float roughness = 0.8;
uniform float cutoff : hint_range(0.05, 0.9) = 0.42;
uniform float mip_alpha_boost : hint_range(0.0, 1.0) = 0.28;
uniform vec3 backlight : source_color = vec3(0.20, 0.23, 0.10);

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
	vec4 tex = texture(albedo_texture, UV);
	vec2 texel = UV * vec2(textureSize(albedo_texture, 0));
	float mip = max(0.0, 0.5 * log2(max(dot(dFdx(texel), dFdx(texel)), dot(dFdy(texel), dFdy(texel)))));
	ALPHA = clamp(tex.a * (1.0 + mip * mip_alpha_boost), 0.0, 1.0);
	ALPHA_SCISSOR_THRESHOLD = cutoff;
	ALPHA_ANTIALIASING_EDGE = cutoff * 0.7;
	ALPHA_TEXTURE_COORDINATE = texel;
	// Crown normals point outwards on purpose; undo the flip on back faces.
	NORMAL = FRONT_FACING ? NORMAL : -NORMAL;
	NORMAL_MAP = texture(normal_texture, UV).rgb;
	NORMAL_MAP_DEPTH = normal_scale;
	ALBEDO = tex.rgb * v_tint * mix(0.42, 1.0, v_ao);
	BACKLIGHT = backlight * v_ao;
	ROUGHNESS = roughness;
	SPECULAR = 0.2;
	AO = v_ao;
	AO_LIGHT_AFFECT = 0.4;
}
