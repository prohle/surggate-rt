"""Check the submitted demo, public links and timing claims without network access."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class PublicationTests(unittest.TestCase):
    def test_video_and_submission_links(self):
        video = "https://www.youtube.com/watch?v=ucWoZ4atXrg"
        submission = "https://devpost.com/software/surggate-rt"
        for path in ("README.md", "docs/codelab.md", "docs/devpost_submission.md",
                     "docs/strategy.md", "pages/index.html", "plan.md"):
            with self.subTest(path=path):
                text = read(path)
                self.assertIn(video, text)
                self.assertIn(submission, text)
        self.assertIn(video, read("SUBMISSION.md"))
        self.assertIn(video, read("docs/demo_script_2m50s.md"))

    def test_published_chapters(self):
        metadata = read("docs/youtube.txt")
        self.assertIn(metadata.splitlines()[0], read("docs/devpost_submission.md"))
        starts = [int(m) * 60 + int(s) for m, s in
                  re.findall(r"^(\d\d):([0-5]\d) ", metadata, re.MULTILINE)]
        self.assertEqual(len(starts), 11)
        self.assertEqual(starts[0], 0)
        for start, end in zip(starts, starts[1:] + [179]):
            self.assertGreaterEqual(end - start, 10)

    def test_freeze_and_matched_trials_remain_distinct(self):
        trace = read("evidence/timeline/FREEZE.txt")
        def timestamp(marker):
            return int(re.search(r"^" + marker + r".*mono_ms=(\d+\.\d{3})$",
                                 trace, re.MULTILINE)[1].replace(".", ""))

        accepted = timestamp("SG_ACCEPT pid=815128 frame=67 ")
        injected = timestamp("EVT FAULT_INJECT=SIGSTOP ")
        stopped = timestamp("SG_STOP pid=815128 ")
        for path in ("README.md", "SUBMISSION.md", "docs/leases.md"):
            for delay in (injected - accepted, stopped - injected, stopped - accepted):
                self.assertIn(f"{delay / 1000:.3f} ms", read(path), path)

        events = read("evidence/leases/release/events.txt")
        for reason in ("heartbeat", "lease"):
            stop = re.search(r"^STOP " + reason + r" (\d+) ", events, re.MULTILINE)
            accepted = re.findall(r"^CMD 4 \d+ (\d+) ", events[:stop.start()], re.MULTILINE)[-1]
            age = int(stop[1]) - int(accepted)
            for path in ("README.md", "SUBMISSION.md", "docs/leases.md", "docs/youtube.txt"):
                self.assertIn(f"{age / 1000:.3f} ms", read(path), path)


if __name__ == "__main__":
    unittest.main()
