from app.orchestrator import testcmd


def test_makefile_test_target(tmp_path):
    (tmp_path / "Makefile").write_text("all:\n\tgcc a.c\n\ntest: all\n\t./a.out\n")
    assert testcmd.detect(tmp_path) == "make test"


def test_makefile_without_test_target(tmp_path):
    (tmp_path / "Makefile").write_text("all:\n\tgcc a.c\n")
    assert testcmd.detect(tmp_path) is None
