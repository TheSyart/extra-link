import unittest


try:
    import server as server_module
    from server import (
        MemoryTaskQueue,
        QueueParseRequest,
        build_callback_payload,
        make_queue_task,
        validate_callback_url,
    )
    SERVER_IMPORT_ERROR = None
except ModuleNotFoundError as exc:
    SERVER_IMPORT_ERROR = exc


@unittest.skipIf(SERVER_IMPORT_ERROR is not None, f"server dependencies missing: {SERVER_IMPORT_ERROR}")
class TestQueueMode(unittest.TestCase):
    def test_callback_url_is_required(self):
        req = QueueParseRequest(input="https://www.bilibili.com/video/BV1Xad1BWEQv/")

        with self.assertRaises(ValueError):
            make_queue_task(req)

    def test_callback_url_must_be_http(self):
        with self.assertRaises(ValueError):
            validate_callback_url("ftp://example.com/callback")

    def test_make_queue_task_accepts_callback_url(self):
        req = QueueParseRequest(
            input="https://www.bilibili.com/video/BV1Xad1BWEQv/",
            callbackUrl="https://example.com/callback",
            taskId="task-1",
            metadata={"traceId": "trace-1"},
        )

        task = make_queue_task(req)

        self.assertEqual(task["taskId"], "task-1")
        self.assertEqual(task["link"], req.input)
        self.assertEqual(task["callbackUrl"], "https://example.com/callback")
        self.assertEqual(task["metadata"]["traceId"], "trace-1")

    def test_make_queue_task_accepts_return_url_alias(self):
        req = QueueParseRequest(
            input="https://www.bilibili.com/video/BV1Xad1BWEQv/",
            returnUrl="https://example.com/return",
        )

        task = make_queue_task(req)

        self.assertEqual(task["callbackUrl"], "https://example.com/return")

    def test_memory_queue_fifo(self):
        queue = MemoryTaskQueue()
        task = {
            "taskId": "task-1",
            "link": "https://www.bilibili.com/video/BV1Xad1BWEQv/",
            "callbackUrl": "https://example.com/callback",
            "metadata": {},
        }

        task_id = queue.enqueue(task)
        dequeued = queue.dequeue(timeout=0)

        self.assertEqual(task_id, "task-1")
        self.assertEqual(dequeued["taskId"], "task-1")

    def test_callback_payload_contains_result_and_metadata(self):
        payload = build_callback_payload(
            "task-1",
            "https://example.com/raw",
            {
                "title": "标题",
                "topic": "#topic",
                "videoId": 123,
                "url": "https://example.com/video.mp4",
                "resource": "bilibili",
            },
            None,
            metadata={"traceId": "trace-1"},
        )

        self.assertEqual(payload["status"], "success")
        self.assertEqual(payload["taskId"], "task-1")
        self.assertEqual(payload["videoId"], "123")
        self.assertEqual(payload["source"], "bilibili")
        self.assertEqual(payload["metadata"]["traceId"], "trace-1")

    def test_internal_task_calls_task_callback_url(self):
        captured = {}

        async def fake_parse_input_text(text):
            return {
                "title": "标题",
                "topic": "",
                "videoId": "BV1",
                "url": "https://example.com/video.mp4",
                "rawUrl": text,
                "resource": "bilibili",
            }

        def fake_send_callback(callback_url, task_id, raw_url, result, error, metadata=None):
            captured["callback_url"] = callback_url
            captured["task_id"] = task_id
            captured["raw_url"] = raw_url
            captured["result"] = result
            captured["error"] = error
            captured["metadata"] = metadata
            return True

        original_parse = server_module.parse_input_text
        original_send_callback = server_module.send_callback
        original_queue = server_module.task_queue
        try:
            server_module.parse_input_text = fake_parse_input_text
            server_module.send_callback = fake_send_callback
            server_module.task_queue = MemoryTaskQueue()

            server_module.process_internal_task(
                {
                    "taskId": "task-1",
                    "link": "https://www.bilibili.com/video/BV1/",
                    "callbackUrl": "https://example.com/callback",
                    "metadata": {"traceId": "trace-1"},
                }
            )
        finally:
            server_module.parse_input_text = original_parse
            server_module.send_callback = original_send_callback
            server_module.task_queue = original_queue

        self.assertEqual(captured["callback_url"], "https://example.com/callback")
        self.assertEqual(captured["task_id"], "task-1")
        self.assertEqual(captured["raw_url"], "https://www.bilibili.com/video/BV1/")
        self.assertEqual(captured["result"]["resource"], "bilibili")
        self.assertIsNone(captured["error"])
        self.assertEqual(captured["metadata"]["traceId"], "trace-1")


if __name__ == "__main__":
    unittest.main()
