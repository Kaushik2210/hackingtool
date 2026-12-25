import hackingtool.cli as hackingtool
from hackingtool.tags import TAXONOMY


def test_recommendation_tags_are_taxonomy_valid():
    # Every curated shortcut must map onto the one canonical vocabulary — guards
    # against typos like the old "port-scanner" (should be "port-scan").
    bad = {phrase: [t for t in tags if t not in TAXONOMY]
           for phrase, tags in hackingtool._RECOMMENDATIONS.items()
           if any(t not in TAXONOMY for t in tags)}
    assert not bad, bad


def test_tag_index_speaks_one_vocabulary_from_real_tags():
    idx = hackingtool._get_all_tags()
    # The whole index is taxonomy-valid (real tags + taxonomy-valid regex fallback).
    assert set(idx) <= set(TAXONOMY), sorted(set(idx) - set(TAXONOMY))
    # A tagged tool contributes exactly its real TAGS — no regex bleed.
    for tool, cat in hackingtool._collect_all_tools():
        if getattr(tool, "TAGS", None):
            here = {tg for tg in idx if (tool, cat) in idx[tg]}
            assert here == set(tool.TAGS), (tool.TITLE, here, tool.TAGS)
            break


def test_legacy_overlay_titles_match_real_tools():
    # Overlays apply by exact title — a typo would silently no-op. Guard it.
    import yaml
    import hackingtool.registry as registry
    f = registry.CATALOG_DIR / "legacy_overlays.yaml"
    entries = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("overlay", [])
    titles = {t.TITLE for t, _ in hackingtool._collect_all_tools()}
    missing = [e["title"] for e in entries if e["title"] not in titles]
    assert not missing, missing
    assert len(entries) >= 90                       # the curated legacy batch landed


def test_free_text_routes_to_recommend(monkeypatch):
    # NL-first: a plain intent string goes to the AI1 free-text path.
    seen = {}
    monkeypatch.setattr(hackingtool, "_recommend_freetext",
                        lambda intent: seen.setdefault("intent", intent))
    hackingtool.recommend_tools("crack a wifi handshake")
    assert seen["intent"] == "crack a wifi handshake"


def test_arg_parser_flags():
    p = hackingtool._build_arg_parser()
    ns = p.parse_args(["--engagement", "acme", "--targets", "example.com", "--ai-summary"])
    assert ns.engagement == "acme"
    assert ns.targets == "example.com"
    assert ns.pipeline is None        # default
    assert ns.ai_summary is True
    assert ns.report is False

def test_pipeline_runs_against_stored_targets(tmp_path, monkeypatch):
    import hackingtool.engagement as engagement
    monkeypatch.setattr(engagement, "ENGAGEMENTS_ROOT", tmp_path)
    engagement.create("acme", targets=["example.com"])  # targets already stored
    called = {}
    def fake_run(e, name):
        called["run"] = name
        return []
    monkeypatch.setattr(hackingtool.orchestrator, "run_pipeline", fake_run)
    monkeypatch.setattr(hackingtool.report, "generate_report", lambda e: e.report_file)
    args = hackingtool._build_arg_parser().parse_args(["--engagement", "acme", "--pipeline", "recon"])
    hackingtool._run_headless(args)
    assert called["run"] == "recon"   # ran with NO --targets

def test_load_targets_inline_vs_file(tmp_path):
    assert hackingtool._load_targets("example.com") == ["example.com"]
    f = tmp_path / "t.txt"
    f.write_text("a.com\nb.com\n\n")
    assert hackingtool._load_targets(str(f)) == ["a.com", "b.com"]


def test_load_targets_strips_bom(tmp_path):
    # Notepad and many Windows editors still write a UTF-8 BOM for "UTF-8".
    # A plain utf-8 decode leaves it attached to the first line as a literal
    # U+FEFF, silently corrupting that one target.
    f = tmp_path / "t.txt"
    f.write_bytes("example.com\nexample.org\n".encode("utf-8-sig"))
    assert hackingtool._load_targets(str(f)) == ["example.com", "example.org"]

def test_run_headless_dispatches(tmp_path, monkeypatch):
    import hackingtool.engagement as engagement
    monkeypatch.setattr(engagement, "ENGAGEMENTS_ROOT", tmp_path)
    called = {}

    def fake_run(e, name):
        called["run"] = name
        return []
    monkeypatch.setattr(hackingtool.orchestrator, "run_pipeline", fake_run)

    def fake_report(e):
        called["report"] = True
        return e.report_file
    monkeypatch.setattr(hackingtool.report, "generate_report", fake_report)

    def fake_summary(e):
        called["summary"] = True
        return "ok"
    monkeypatch.setattr(hackingtool.ai_summary, "summarize", fake_summary)

    args = hackingtool._build_arg_parser().parse_args(
        ["--engagement", "acme", "--targets", "example.com", "--ai-summary"])
    hackingtool._run_headless(args)

    assert called["run"] == "recon"
    assert called["report"] is True
    assert called["summary"] is True


def test_ai_summary_write_is_atomic(tmp_path, monkeypatch):
    # Same reasoning as report.generate_report / ai_report.draft_report: a crash
    # mid-write must not truncate a finished summary.md, and non-ASCII AI output
    # (em dashes, bullets) must not mangle on a non-UTF-8 platform default.
    import hackingtool.engagement as engagement
    import hackingtool.storage as storage
    import pytest

    monkeypatch.setattr(engagement, "ENGAGEMENTS_ROOT", tmp_path)
    e = engagement.get_or_create("acme", ["example.com"])
    (e.workspace / "summary.md").write_text("OLD SUMMARY", encoding="utf-8")

    monkeypatch.setattr(hackingtool.ai_summary, "summarize", lambda e: "fresh \u2014 summary")

    def flaky_replace(src, dst):
        raise OSError("disk full")
    monkeypatch.setattr(storage.os, "replace", flaky_replace)

    args = hackingtool._build_arg_parser().parse_args(["--engagement", "acme", "--ai-summary"])
    with pytest.raises(OSError):
        hackingtool._run_headless(args)
    assert (e.workspace / "summary.md").read_text(encoding="utf-8") == "OLD SUMMARY"


def test_classic_menu_runs_slash_commands(monkeypatch):
    # The classic menu searched for "quit" / "config" instead of running them.
    searched, configured = [], []
    inputs = iter(["/config theme", "", "/subdomain", "/quit"])
    monkeypatch.setattr(hackingtool, "build_menu", lambda: None)
    monkeypatch.setattr(hackingtool, "ask", lambda *a, **k: next(inputs))
    monkeypatch.setattr(hackingtool, "search_tools", lambda query=None: searched.append(query))
    monkeypatch.setattr(hackingtool, "config_command", configured.append)
    hackingtool.interact_menu()
    assert configured == ["theme"]
    assert searched == ["subdomain"]
