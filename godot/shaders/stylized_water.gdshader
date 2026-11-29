shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_opaque, cull_disabled;

uniform vec4 shallow_color : source_color = vec4(0.439, 0.714, 0.765, 1.0);
uniform vec4 middle_color : source_color = vec4(0.314, 0.561, 0.643, 1.0);
uniform vec4 deep_color : source_color = vec4(0.212, 0.435, 0.525, 1.0);
uniform vec4 foam_color : source_color = vec4(0.859, 0.933, 0.941, 1.0);
uniform vec3 atmosphere_tint : source_color = vec3(1.0);
uniform float atmosphere_brightness : hint_range(0.35, 1.1, 0.01) = 1.0;
uniform float water_opacity : hint_range(0.35, 1.0, 0.01) = 1.0;
uniform float wave_strength : hint_range(0.0, 0.5, 0.01) = 0.08;
uniform float wave_speed : hint_range(0.0, 2.0, 0.01) = 0.28;
uniform float current_speed : hint_range(0.0, 3.0, 0.01) = 0.42;
uniform float reflection_intensity : hint_range(0.0, 0.5, 0.01) = 0.12;
uniform float fresnel_intensity : hint_range(0.0, 0.5, 0.01) = 0.16;
uniform float foam_intensity : hint_range(0.0, 1.0, 0.01) = 0.14;
uniform float depth_transition : hint_range(0.05, 1.0, 0.01) = 0.62;
uniform bool flowing_water = false;

varying float shoreline_weight;

void vertex() {
	shoreline_weight = COLOR.r;
}

void fragment() {
	float phase;
	if (flowing_water) {
		// UV.y is accumulated distance along the river center line in world metres.
		phase = UV.y * 0.72 - TIME * current_speed;
	} else {
		phase = UV.x * 2.3 + UV.y * 1.7 + TIME * wave_speed;
	}
	float ripple = sin(phase) * 0.5 + sin(phase * 0.57 + UV.x * 2.1) * 0.25;
	float depth = clamp(shoreline_weight + ripple * wave_strength * 0.18, 0.0, 1.0);
	vec3 water_color = mix(deep_color.rgb, middle_color.rgb, smoothstep(0.18, 0.7, depth));
	float shallow_start = clamp(1.0 - depth_transition, 0.05, 0.95);
	water_color = mix(water_color, shallow_color.rgb, smoothstep(shallow_start, 1.0, depth));
	float view_fresnel = pow(1.0 - clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0), 3.0);
	float glint = max(ripple, 0.0) * reflection_intensity * 0.16;
	float shoreline_foam = smoothstep(0.78, 1.0, shoreline_weight) * foam_intensity * 0.22;
	water_color = mix(water_color, foam_color.rgb, clamp(view_fresnel * fresnel_intensity + glint + shoreline_foam, 0.0, 0.22));
	ALBEDO = water_color * atmosphere_tint * atmosphere_brightness;
	ALPHA = clamp(water_opacity + view_fresnel * 0.05 + max(ripple, 0.0) * foam_intensity * 0.025, 0.35, 1.0);
}
