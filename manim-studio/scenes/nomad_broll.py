from manim import *

class NomadRadarBroll(Scene):
    def construct(self):
        self.camera.background_color = "#05070e"
        grid = NumberPlane(
            background_line_style={"stroke_color": "#1e293b", "stroke_width": 1.2, "stroke_opacity": 0.45},
            axis_config={"stroke_opacity": 0},
        )
        self.add(grid)

        rings = VGroup(*[
            Circle(radius=r, color="#f97316" if i % 2 == 0 else "#38bdf8", stroke_width=2.2, stroke_opacity=0.65)
            for i, r in enumerate([0.9, 1.7, 2.5, 3.2])
        ])
        crosshair_h = Line(LEFT * 4, RIGHT * 4, color="#f97316", stroke_width=1.5, stroke_opacity=0.5)
        crosshair_v = Line(DOWN * 3.5, UP * 3.5, color="#f97316", stroke_width=1.5, stroke_opacity=0.5)
        core = RegularPolygon(n=6, radius=0.55, color="#f97316", fill_opacity=0.25)

        self.play(
            LaggedStart(*[Create(c) for c in rings], lag_ratio=0.15),
            Create(crosshair_h),
            Create(crosshair_v),
            FadeIn(core, scale=0.5),
            run_time=2.5,
        )
        self.play(
            Rotate(core, angle=PI, run_time=3.5, rate_func=linear),
            rings[1].animate.scale(1.12),
            rings[2].animate.scale(0.92),
            run_time=3.5,
        )
