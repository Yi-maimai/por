"""Create the example template (run this first); the package ships no pptx."""
from pptx import Presentation


def main() -> None:
    prs = Presentation()
    prs.save("template.pptx")
    print("wrote template.pptx")


if __name__ == "__main__":
    main()
