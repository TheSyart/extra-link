import os
import unittest


LIVE_LINKS = {
    "bilibili": {
        "input": "https://www.bilibili.com/video/BV1Xad1BWEQv/?share_source=copy_web&vd_source=530b14a414ea4c60e7e8ba52bc32cf4d",
        "title_contains": "claude opus4.7",
    },
    "douyin": {
        "input": "0.76 b@n.qr mQx:/ 11/07 claude opus4.7 评测：虽残犹强？？？ # claude # ai # 测评 # 模型 # anthropic  https://v.douyin.com/t50Bg_idlk8/ 复制此链接，打开Dou音搜索，直接观看视频！",
        "title_contains": "claude opus4.7",
    },
    "kuaishou": {
        "input": "https://www.kuaishou.com/f/X-7s76QHHXcOi10j",
    },
    "xhs": {
        "input": "5 【当我和男友第一次住酒店时 - 小猫故事屋 | 小红书 - 你的生活兴趣社区】 😆 LCOIF3kI3YEW8a8 😆 https://www.xiaohongshu.com/discovery/item/69ed7d03000000003601f182?source=webshare&xhsshare=pc_web&xsec_token=AB9oUtpvIDXnCnB6uJ8SgJQpPRtz-G7nST74cs_i3VHa0=&xsec_source=pc_share",
        "title_contains": "当我和男友第一次住酒店时",
    },
}


@unittest.skipUnless(
    os.getenv("EXTRA_LINK_RUN_LIVE_TESTS") == "1",
    "set EXTRA_LINK_RUN_LIVE_TESTS=1 to run live platform parsing tests",
)
class TestLiveLinks(unittest.IsolatedAsyncioTestCase):
    async def test_live_links_parse_successfully(self):
        from server import parse_input_text

        for platform, case in LIVE_LINKS.items():
            with self.subTest(platform=platform):
                result = await parse_input_text(case["input"])

                self.assertEqual(result["resource"], platform)
                self.assertTrue(result["title"])
                self.assertTrue(result["videoId"])
                self.assertTrue(result["url"].startswith(("http://", "https://")))

                title_contains = case.get("title_contains")
                if title_contains:
                    self.assertIn(title_contains.lower(), result["title"].lower())


if __name__ == "__main__":
    unittest.main()
