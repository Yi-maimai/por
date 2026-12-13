"""Create the starting deck for the example (run this first)."""
from pptx import Presentation


def main() -> None:
    prs = Presentation()
    layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = "土壤湿度传感器：要点"
    body = slide.placeholders[1]
    body.text = "精度 2.5 %，样本 40；现场 12 个地块平均绝对误差 3.1 %。"
    body.text_frame.add_paragraph().text = "功耗 3.2 mW，采样 10 Hz，成本 8.5 USD。"
    slide.notes_slide.notes_text_frame.text = "开场：先说结论，再讲证据来源。"
    second = prs.slides.add_slide(layout)
    second.shapes.title.text = "方法"
    second.placeholders[1].text = "两个电极 + 12 位 ADC，标定 40 个样本。"
    prs.save("start.pptx")
    print("wrote start.pptx")


if __name__ == "__main__":
    main()
