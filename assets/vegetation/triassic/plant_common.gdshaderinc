// Shared by plant_solid and plant_cutout.
// Vertex colour: R main sway, G phase, B limb and leaf movement, A ambient occlusion.
uniform float wind_strength : hint_range(0.0, 3.0) = 0.6;
uniform vec2 wind_direction = vec2(1.0, 0.35);
uniform vec3 tip_tint : source_color = vec3(1.0);
uniform float tint_variation : hint_range(0.0, 0.5) = 0.16;
// Set per plant by TreeFader: 0 solid, 1 gone.
instance uniform float fade : hint_range(0.0, 1.0) = 0.0;
// Metres of trunk a gone plant leaves standing, to mark where it still blocks the way.
uniform float stump_height = 0.45;
varying float v_height;
varying float v_ao;
varying vec3 v_tint;

vec3 sway(vec3 world, vec3 root, vec4 c, float t) {
	float field = dot(root.xz, vec2(0.071, 0.053));
	float gust = 0.55 + 0.45 * sin(t * 0.45 + field * 2.0);
	float main_bend = c.r * (sin(t * 1.1 + field * 6.0) * 0.5 + 0.55) * gust;
	float limb = c.b * 0.14 * sin(t * 2.3 + c.g * 6.283 + field);
	float flutter = c.b * 0.03 * sin(t * 6.1 + c.g * 31.0 + dot(world, vec3(2.1, 1.3, 1.7)));
	vec2 dir = normalize(wind_direction);
	return vec3(dir.x, 0.0, dir.y) * (main_bend + limb) * wind_strength
			+ vec3(0.0, limb * 0.5 + flutter, 0.0) * wind_strength;
}

// True for the screen pixels a fading plant gives up. The noise only shows during the short
// change; at 1 everything above the stump is gone, so no pattern is left on screen.
bool faded_out(vec2 pixel) {
	if (v_height < stump_height) {
		return false;
	}
	return fract(52.9829189 * fract(dot(floor(pixel), vec2(0.06711056, 0.00583715)))) < fade;
}

vec3 plant_tint(vec3 root, vec4 c) {
	float r = fract(sin(dot(floor(root.xz * 10.0), vec2(12.9898, 78.233))) * 43758.5453);
	float q = fract(r * 17.31);
	vec3 v = vec3(1.0 + (q - 0.4) * tint_variation, 1.0, 1.0 - q * tint_variation)
			* (1.0 + (r - 0.5) * 2.0 * tint_variation);
	return v * mix(vec3(1.0), tip_tint, clamp(c.r, 0.0, 1.0));
}
