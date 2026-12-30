from unittest.mock import patch

from hackingtool.tools.others.socialmedia_finder import SocialScan


def test_socialscan_splits_multiple_queries_into_separate_args():
    # The prompt tells the user to space-separate a username and an email
    # if they want to check both. socialscan's CLI takes each query as its
    # own positional argument, so "alice bob@example.com" must become two
    # argv entries, not one literal string socialscan can't match.
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)

    with patch("builtins.input", return_value="alice bob@example.com"), \
            patch("hackingtool.tools.others.socialmedia_finder.subprocess.run", fake_run):
        SocialScan().run()

    assert calls == [["sudo", "socialscan", "alice", "bob@example.com"]]


def test_socialscan_single_query_still_works():
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)

    with patch("builtins.input", return_value="alice"), \
            patch("hackingtool.tools.others.socialmedia_finder.subprocess.run", fake_run):
        SocialScan().run()

    assert calls == [["sudo", "socialscan", "alice"]]
