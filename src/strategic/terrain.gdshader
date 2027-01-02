shader_type spatial;
render_mode diffuse_burley, specular_disabled;
// Strategic map ground: country colour from the mesh, broken up by noise, bare on slopes.
uniform vec3 rock_color : source_color = vec3(0.40, 0.31, 0.24);
varying vec3 v_world;
varying vec3 v_normal;

float hash(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float value_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
			mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_normal = NORMAL;
}

void fragment() {
	float broad = value_noise(v_world.xz * 0.35) * 0.6 + value_noise(v_world.xz * 1.1) * 0.4;
	float fine = value_noise(v_world.xz * 4.0) * 0.6 + value_noise(v_world.xz * 9.0) * 0.4;
	vec3 ground = COLOR.rgb * (0.74 + 0.34 * broad + 0.20 * fine);
	float slope = smoothstep(0.86, 0.68, normalize(v_normal).y + (fine - 0.5) * 0.10);
	ground = mix(ground, rock_color * (0.65 + 0.6 * fine), slope);
	float wet = smoothstep(0.55, 0.05, v_world.y);
	ALBEDO = ground * mix(1.0, 0.62, wet);
	ROUGHNESS = 1.0;
}
