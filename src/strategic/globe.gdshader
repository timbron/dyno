shader_type spatial;
render_mode unshaded;

// Draws the globe from the land mask and the belt colours, by direction from its middle.
uniform sampler2D mask : filter_linear, repeat_enable;
uniform sampler2D tint : filter_linear, repeat_enable;
uniform vec3 ocean : source_color;
uniform vec3 shelf : source_color;
// 1 while choosing where to begin: country that cannot be chosen is dimmed.
uniform float choosing = 0.0;

varying vec3 local;

void vertex() {
	local = VERTEX;
}

float hash(vec3 p) {
	return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453);
}

float noise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x),
			mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y);
	float b = mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x),
			mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y);
	return mix(a, b, f.z);
}

void fragment() {
	vec3 d = normalize(local);
	vec2 uv = vec2(atan(d.x, d.z) / TAU + 0.5, 0.5 - asin(clamp(d.y, -1.0, 1.0)) / PI);
	vec3 m = textureLod(mask, uv, 0.0).rgb;
	vec4 belt = textureLod(tint, uv, 0.0);
	float grain = noise(d * 26.0) * 0.6 + noise(d * 70.0) * 0.4;
	vec3 land = belt.rgb * (0.82 + grain * 0.36);
	land = mix(land, land * 0.75, choosing * (1.0 - step(0.5, belt.a)));
	vec3 sea = mix(ocean, shelf, smoothstep(0.3, 0.7, m.g));
	float edge = max(fwidth(m.r), 0.02);
	vec3 colour = mix(sea, land, smoothstep(0.5 - edge, 0.5 + edge, m.r));
	colour += vec3(0.10) * (1.0 - smoothstep(0.0, fwidth(d.y) * 1.2, abs(d.y)));
	ALBEDO = colour * (0.45 + 0.55 * clamp(dot(NORMAL, VIEW), 0.0, 1.0));
}
