import argparse

from plot_generator import generate_layout


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate a Phase 3 land layout.")
    parser.add_argument("--input-json", required=True)
    parser.add_argument("--output-glb", required=True)
    arguments = parser.parse_args(argv)
    return generate_layout(arguments.input_json, arguments.output_glb)


if __name__ == "__main__":
    main()
