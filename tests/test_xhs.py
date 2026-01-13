import json
import unittest
from pharse.xhs import XHSExtractor


MOCK_HTML = """
<!DOCTYPE html>
<html>
<head><title>测试笔记</title></head>
<body>
<script>
window.__INITIAL_STATE__ = {
  "noteData": {
    "data": {
      "noteData": {
        "title": "示例视频标题",
        "desc": "描述文本",
        "type": "video",
        "video": {
          "media": {
            "video": { "videoId": 137711903817440140 },
            "stream": {
              "h264": [{"masterUrl": "http://example.com/1.mp4"}],
              "h265": []
            }
          }
        }
      }
    }
  }
}
</script>
</body>
</html>
"""


class TestXHSExtractor(unittest.TestCase):
    def setUp(self):
        self.ex = XHSExtractor()

    def test_parse_initial_state(self):
        note = self.ex.parse_initial_state(MOCK_HTML)
        self.assertIn("video", note)
        self.assertIn("media", note["video"])

    def test_extract_fields(self):
        note = self.ex.parse_initial_state(MOCK_HTML)
        title = (note.get("title") or "") + " " + (note.get("desc") or "")
        self.assertEqual(title.strip(), "示例视频标题 描述文本")
        video_id = note["video"]["media"]["video"]["videoId"]
        self.assertEqual(video_id, 137711903817440140)
        stream = note["video"]["media"]["stream"]
        self.assertIn("h264", stream)

    def test_full_extract_flow(self):
        # Patch network-dependent methods to use mock HTML
        self.ex.fetch_html = lambda _: MOCK_HTML
        url = "https://www.xiaohongshu.com/explore/ABC123"
        result = self.ex.extract(url)
        self.assertEqual(result.title, "示例视频标题 描述文本")
        self.assertEqual(result.videoId, 137711903817440140)
        self.assertEqual(result.url, "http://example.com/1.mp4")

    def test_short_link_resolution(self):
        # Simulate short link resolving to explore URL
        self.ex.resolve_final_url = lambda u: "https://www.xiaohongshu.com/explore/ABC123"
        self.ex.fetch_html = lambda _: MOCK_HTML
        short_url = "http://xhslink.com/o/AVOkbcCmeab"
        result = self.ex.extract(short_url)
        self.assertEqual(result.title, "示例视频标题 描述文本")
        self.assertEqual(result.videoId, 137711903817440140)
        self.assertEqual(result.url, "http://example.com/1.mp4")


if __name__ == "__main__":
    unittest.main()
