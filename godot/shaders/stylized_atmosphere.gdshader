shader_type sky;

uniform vec3 sky_top_color = vec3(0.095, 0.27, 0.56);
uniform vec3 horizon_color = vec3(0.68, 0.76, 0.78);
uniform vec3 ground_color = vec3(0.34, 0.37, 0.33);
uniform vec3 sun_direction = vec3(0.0, 1.0, 0.0);
uniform vec3 moon_direction = vec3(0.0, -1.0, 0.0);
uniform float sun_visibility : hint_range(0.0, 1.0) = 1.0;
uniform float moon_visibility : hint_range(0.0, 1.0) = 0.0;
uniform float star_visibility : hint_range(0.0, 1.0) = 0.0;
uniform bool clouds_enabled = false;


float hash_cell(vec3 cell) {
	return fract(sin(dot(cell, vec3(127.1, 311.7, 74.7))) * 43758.5453);
}


void sky() {
	vec3 direction = normalize(EYEDIR);
	float elevation = clamp(direction.y, -1.0, 1.0);
	float upper_gradient = smoothstep(-0.035, 0.72, elevation);
	float lower_gradient = smoothstep(-0.23, -0.005, elevation);
	vec3 color = mix(ground_color, horizon_color, lower_gradient);
	color = mix(color, sky_top_color, upper_gradient);
	float haze_band = exp(-abs(elevation) * 7.0);
	color = mix(color, horizon_color, haze_band * 0.06);

	float sun_dot = dot(direction, normalize(sun_direction));
	float sun_disk = smoothstep(0.99988, 0.99996, sun_dot) * sun_visibility;
	float sun_glow = pow(max(sun_dot, 0.0), 80.0) * sun_visibility * 0.20;
	color = mix(color, vec3(1.0, 0.78, 0.49), sun_glow);
	color = mix(color, vec3(1.0, 0.94, 0.80), sun_disk);

	float moon_dot = dot(direction, normalize(moon_direction));
	float moon_disk = smoothstep(0.999945, 0.999975, moon_dot) * moon_visibility;
	float moon_glow = pow(max(moon_dot, 0.0), 150.0) * moon_visibility * 0.16;
	color = mix(color, vec3(0.56, 0.67, 0.88), moon_glow);
	color = mix(color, vec3(0.78, 0.84, 0.96), moon_disk);

	if (star_visibility > 0.001) {
		vec3 star_grid = direction * 300.0;
		vec3 star_cell = floor(star_grid);
		vec3 star_local = fract(star_grid) - vec3(0.5);
		float star_shape = 1.0 - smoothstep(0.06, 0.19, length(star_local));
		float star_select = step(0.9972, hash_cell(star_cell));
		float stars = star_shape * star_select * star_visibility * smoothstep(-0.02, 0.10, elevation);
		color += vec3(0.62, 0.72, 0.96) * stars * 0.8;
	}

	if (clouds_enabled && elevation > 0.025 && elevation < 0.62) {
		vec2 cloud_uv = direction.xz / max(elevation, 0.08);
		float broad = sin(cloud_uv.x * 2.6 + sin(cloud_uv.y * 1.8 + TIME * 0.008));
		float detail = cos(cloud_uv.y * 4.1 - cloud_uv.x * 1.7 + TIME * 0.006);
		float cloud_shape = smoothstep(0.42, 0.98, broad * 0.58 + detail * 0.42);
		float cloud_amount = cloud_shape * smoothstep(0.02, 0.18, elevation) * sun_visibility * 0.34;
		color = mix(color, mix(horizon_color, vec3(0.94, 0.95, 0.96), 0.65), cloud_amount);
	}
	COLOR = color;
}
