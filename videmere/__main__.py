import sys


def main() -> int:
    args = sys.argv[1:]
    if args and args[0] == "--console":
        from .cli import main as console
        return console(args[1:])
    from .gui import run
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
