import argparse
import http.cookiejar
import json
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, build_opener


class Client:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")
        self.opener = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.token = None

    def request(self, method, path, data=None):
        from urllib.request import Request
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["X-CSRF-Token"] = self.token
        body = json.dumps(data).encode("utf-8") if data is not None else None
        response = self.opener.open(Request(self.base_url + path, body, headers, method=method), timeout=10)
        raw = response.read()
        return json.loads(raw) if raw else None

    def login(self, login, password):
        result = self.request("POST", "/api/session", {"login": login, "password": password})
        self.token = result["csrf_token"]
        return result["user"]


def main():
    parser = argparse.ArgumentParser(description="Check normal features of a running Helpdesk instance")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    alice, support = Client(args.base_url), Client(args.base_url)
    assert alice.request("GET", "/api/health")["status"] == "ok"
    user = alice.login("alice", "alice_pass")
    support.login("support", "support_pass")
    ticket = alice.request("POST", "/api/tickets", {"title": "Нужна помощь с монитором", "description": "Изображение пропадает после подключения кабеля."})
    assert ticket["owner_id"] == user["id"]
    assert any(item["id"] == ticket["id"] for item in alice.request("GET", "/api/tickets?" + urlencode({"q": "монитором"})))
    path = f"/api/tickets/{ticket['id']}"
    alice.request("PATCH", path, {"description": "Проверили другой кабель, проблема осталась."})
    body = "Проверили подключение.\nПрикладывать файлы пока не требуется."
    comment = alice.request("POST", path + "/comments", {"body": body})
    assert comment["body"] == body
    assert any(item["body"] == body for item in support.request("GET", path)["comments"])
    assert support.request("PATCH", path + "/status", {"status": "in_progress"})["status"] == "in_progress"
    assert alice.request("PATCH", "/api/me", {"display_name": "Алиса"})["user"]["display_name"] == "Алиса"
    alice.request("DELETE", "/api/session")
    support.request("DELETE", "/api/session")
    print("Normal features work: login, search, creation, editing, comments, status, profile and logout.")


if __name__ == "__main__":
    try:
        main()
    except (HTTPError, OSError, AssertionError, KeyError) as error:
        raise SystemExit(f"Check did not complete: {error}")
