import sys

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        from calibrator import selftest
        sys.exit(selftest.run(sys.argv[2]))
    from calibrator.app import Application
    sys.exit(Application().exec())
