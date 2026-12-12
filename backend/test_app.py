import io
import json
import threading
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from http.server import ThreadingHTTPServer

from app import AppError, ConfConnectHandler, validate_document


def make_docx() -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")
    return output.getvalue()


class DocumentValidationTests(unittest.TestCase):
    def test_accepts_a_well_formed_pdf(self) -> None:
        name, detail = validate_document("paper.pdf", b"%PDF-1.7\nbody\n%%EOF")
        self.assertEqual(name, "PDF structure")
        self.assertIn("end marker", detail)

    def test_rejects_a_pdf_without_a_valid_header(self) -> None:
        with self.assertRaisesRegex(AppError, "incomplete or unreadable"):
            validate_document("paper.pdf", b"not a pdf\n%%EOF")

    def test_accepts_a_docx_with_required_package_members(self) -> None:
        name, _ = validate_document("paper.docx", make_docx())
        self.assertEqual(name, "DOCX structure")

    def test_zip_requires_a_paper_file(self) -> None:
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr("notes.txt", "draft")
        with self.assertRaisesRegex(AppError, "at least one PDF or DOCX"):
            validate_document("submission.zip", output.getvalue())

    def test_rejects_unsupported_extensions_and_oversized_files(self) -> None:
        with self.assertRaisesRegex(AppError, "Choose a PDF, DOCX, or ZIP"):
            validate_document("paper.txt", b"paper")
        with self.assertRaisesRegex(AppError, "20 MB or smaller"):
            validate_document("paper.pdf", b"x" * (20 * 1024 * 1024 + 1))


class ApiFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data_directory = tempfile.TemporaryDirectory()
        cls.data_file = Path(cls.data_directory.name) / "store.json"
        cls.data_patch = patch("app.DATA_FILE", cls.data_file)
        cls.data_patch.start()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), ConfConnectHandler)
        cls.server_thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.server_thread.join()
        cls.data_patch.stop()
        cls.data_directory.cleanup()

    def post_json_response(self, path: str, payload: dict, cookie: str | None = None) -> tuple[dict, object]:
        headers = {"Content-Type": "application/json"}
        if cookie:
            headers["Cookie"] = cookie
        request = Request(
            f"{self.base_url}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urlopen(request) as response:
            return json.loads(response.read()), response.headers

    def post_json(self, path: str, payload: dict) -> dict:
        result, _ = self.post_json_response(path, payload)
        return result

    def get_state(self, cookie: str | None = None) -> dict:
        headers = {"Cookie": cookie} if cookie else {}
        with urlopen(Request(f"{self.base_url}/api/state", headers=headers)) as response:
            return json.loads(response.read())

    def test_create_conference_persists_to_workspace_state(self) -> None:
        result = self.post_json(
            "/api/conferences",
            {
                "title": "Research Forum",
                "date": "2027-01-15",
                "location": "Online",
                "description": "",
            },
        )
        self.assertEqual(result["conference"]["title"], "Research Forum")
        self.assertEqual(self.get_state()["conferences"][0]["location"], "Online")

    def test_valid_paper_check_uses_one_credit_and_invalid_file_uses_none(self) -> None:
        boundary = "confconnect-test-boundary"

        def multipart(filename: str, content: bytes) -> bytes:
            return (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"venue\"\r\n\r\nIEEE\r\n"
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
                "Content-Type: application/pdf\r\n\r\n"
            ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")

        valid_request = Request(
            f"{self.base_url}/api/papers/check",
            data=multipart("paper.pdf", b"%PDF-1.7\npaper\n%%EOF"),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with urlopen(valid_request) as response:
            result = json.loads(response.read())
        self.assertEqual(result["state"]["credits"]["paper"], 2)

        invalid_request = Request(
            f"{self.base_url}/api/papers/check",
            data=multipart("broken.pdf", b"not a pdf"),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(invalid_request)
        self.assertEqual(error.exception.code, 400)
        self.assertEqual(self.get_state()["credits"]["paper"], 2)

    def test_credit_top_up_rejects_non_integer_amounts(self) -> None:
        with self.assertRaises(HTTPError) as error:
            self.post_json("/api/credits/top-up", {"amount": 10.5})
        self.assertEqual(error.exception.code, 400)
        self.assertEqual(self.get_state()["credits"]["marketing"], 40)

    def test_login_session_is_removed_by_logout(self) -> None:
        login, headers = self.post_json_response(
            "/api/login",
            {"name": "Session Test", "email": "session-test@example.com"},
        )
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.assertEqual(self.get_state(cookie)["user"]["email"], "session-test@example.com")

        self.post_json_response("/api/logout", {}, cookie)

        self.assertIsNone(self.get_state(cookie)["user"])


if __name__ == "__main__":
    unittest.main()
