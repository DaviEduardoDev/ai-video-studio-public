from manim import *


class AIVideoShowcase(Scene):
    """
    Cena de demonstração em Manim (Python) pronta para ser editada ou expandida
    pelo OpenCode / Aider usando o Qwen3-Coder:30b local.

    Para renderizar:
      ./render.sh AIVideoShowcase
    """

    def construct(self):
        self.camera.background_color = "#030712"

        # Título principal e subtítulo
        title = Text("Qwen3-Coder 30B + Manim", font_size=52, weight=BOLD, color=WHITE)
        title.set_color_by_gradient("#ffffff", "#38bdf8")
        subtitle = Text(
            "Animações Matemáticas & Técnicas Geradas Localmente",
            font_size=26,
            color="#94a3b8",
        )
        header = VGroup(title, subtitle).arrange(DOWN, buff=0.35).to_edge(UP, buff=0.8)

        self.play(FadeIn(title, shift=DOWN * 0.3), run_time=0.9)
        self.play(FadeIn(subtitle, shift=UP * 0.2), run_time=0.7)

        # Grafo / Rede Neural estilizada (MoE Architecture)
        left_nodes = VGroup(*[Circle(radius=0.22, color="#38bdf8", fill_opacity=0.25) for _ in range(3)])
        left_nodes.arrange(DOWN, buff=0.55).shift(LEFT * 3.5 + DOWN * 0.5)

        experts = VGroup(*[RoundedRectangle(width=1.8, height=0.65, corner_radius=0.15, color="#818cf8", fill_opacity=0.2) for _ in range(4)])
        experts.arrange(DOWN, buff=0.35).shift( DOWN * 0.5)

        expert_labels = VGroup(*[
            Text(f"Expert {i+1}", font_size=20, color="#e2e8f0").move_to(experts[i].get_center())
            for i in range(4)
        ])

        output_node = Circle(radius=0.38, color="#34d399", fill_opacity=0.3).shift(RIGHT * 3.5 + DOWN * 0.5)
        output_label = Text(" Vídeo MP4", font_size=22, color="#34d399").next_to(output_node, DOWN, buff=0.25)

        edges = VGroup()
        active_edges = VGroup()
        for i, l_node in enumerate(left_nodes):
            for j, exp in enumerate(experts):
                line = Line(l_node.get_right(), exp.get_left(), stroke_width=1.8, stroke_opacity=0.35, color="#475569")
                edges.add(line)
                if j in (1, 2):
                    active_line = Line(l_node.get_right(), exp.get_left(), stroke_width=3.5, color="#38bdf8")
                    active_edges.add(active_line)

        out_edges = VGroup()
        for j in (1, 2):
            out_edges.add(
                Line(experts[j].get_right(), output_node.get_left(), stroke_width=3.5, color="#34d399")
            )

        self.play(
            LaggedStart(*[Create(n) for n in left_nodes], lag_ratio=0.15),
            LaggedStart(*[Create(e) for e in experts], lag_ratio=0.12),
            FadeIn(expert_labels),
            run_time=1.2,
        )
        self.play(Create(edges), Create(output_node), Write(output_label), run_time=1.0)

        # Destaca ativação esparsa (MoE 3B ativos de 30B)
        self.play(
            Create(active_edges),
            experts[1].animate.set_style(fill_opacity=0.55, stroke_color="#38bdf8"),
            experts[2].animate.set_style(fill_opacity=0.55, stroke_color="#38bdf8"),
            Create(out_edges),
            output_node.animate.scale(1.15).set_fill(opacity=0.6),
            run_time=1.2,
        )

        self.wait(1.2)
