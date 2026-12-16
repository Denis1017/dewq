import argparse
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import socket
import secrets
import subprocess
import sys
import threading
import time
import uuid
import venv


ROOT = Path(__file__).resolve().parent
ENVIRONMENT = ROOT / ".venv"
PYTHON = ENVIRONMENT / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUIREMENTS = ROOT / "requirements.txt"
STATE_NAME = ".helpdesk-runtime.json"
CONTROL_LIMIT = 4096
STOP_TIMEOUT = 15


def run(arguments, **kwargs):
    return subprocess.run([str(item) for item in arguments], cwd=ROOT, check=True, **kwargs)


def check_python():
    if sys.version_info[:2] != (3, 14):
        raise RuntimeError("CPython 3.14 is required. Set its path in HELPDESK_PYTHON or use py -3.14.")


def setup():
    check_python()
    if not PYTHON.exists():
        print("Creating a separate Python environment...", flush=True)
        venv.EnvBuilder(with_pip=True).create(ENVIRONMENT)
    digest = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    marker = ENVIRONMENT / ".requirements.sha256"
    if not marker.exists() or marker.read_text().strip() != digest:
        print("Installing dependencies. Internet access is required for the initial setup...", flush=True)
        run([PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "-r", REQUIREMENTS])
        marker.write_text(digest + "\n", encoding="utf-8")
    return PYTHON


def data_directory():
    return Path(os.environ.get("HELPDESK_DATA_DIR", ROOT / "data")).resolve()


def check_directory(directory):
    directory.mkdir(parents=True, exist_ok=True)
    probe = directory / f".write-check-{uuid.uuid4().hex}"
    try:
        probe.write_text("ok", encoding="utf-8")
    finally:
        probe.unlink(missing_ok=True)


def check_dependencies():
    code = "import importlib.metadata,json; print(json.dumps({n:importlib.metadata.version(n) for n in ['fastapi','uvicorn','pydantic']},sort_keys=True))"
    result = run([PYTHON, "-c", code], capture_output=True, text=True)
    return json.loads(result.stdout)


def available_port(port):
    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", port))
        except OSError as error:
            raise RuntimeError(f"Port {port} is in use or unavailable. Choose another port: start --port 8001.") from error


@contextmanager
def data_lock():
    handle = (data_directory() / ".launcher.lock").open("a+b")
    try:
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError("This database is already in use. Stop the running Helpdesk instance first.") from error
        yield
    finally:
        handle.close()


def identity():
    return {"root": str(ROOT), "data": str(data_directory())}


def state_path():
    return data_directory() / STATE_NAME


def read_state():
    try:
        with state_path().open("rb") as handle:
            raw = handle.read(CONTROL_LIMIT + 1)
    except FileNotFoundError:
        return None
    try:
        if len(raw) > CONTROL_LIMIT:
            raise ValueError("oversized state")
        state = json.loads(raw)
        valid = (type(state) is dict and state.get("version") == 1
                 and all(state.get(key) == value for key, value in identity().items())
                 and type(state.get("port")) is int and 1 <= state["port"] <= 65535
                 and type(state.get("pid")) is int and state["pid"] > 0
                 and type(state.get("app_port")) is int and 1 <= state["app_port"] <= 65535
                 and type(state.get("instance")) is str and len(state["instance"]) == 32
                 and type(state.get("token")) is str and len(state["token"]) == 64)
        if not valid:
            raise ValueError("invalid state")
        bytes.fromhex(state["token"])
        return state
    except (ValueError, TypeError, KeyError, RecursionError) as error:
        raise RuntimeError("Runtime control data is corrupt or belongs to another copy. No processes were affected.") from error


def write_state(state):
    target = state_path()
    temporary = target.with_name(f"{STATE_NAME}.{state['instance']}.tmp")
    try:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(state, handle, ensure_ascii=True)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def clear_state(state):
    try:
        current = read_state()
        if current and hmac.compare_digest(current["token"], state["token"]) and current["instance"] == state["instance"]:
            state_path().unlink(missing_ok=True)
    except (OSError, RuntimeError):
        pass


def signature(state, payload):
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    return hmac.new(bytes.fromhex(state["token"]), encoded, hashlib.sha256).hexdigest()


def send_message(connection, state, payload):
    wire = json.dumps({"payload": payload, "proof": signature(state, payload)}, separators=(",", ":")).encode("ascii") + b"\n"
    if len(wire) > CONTROL_LIMIT:
        raise ValueError("oversized message")
    connection.sendall(wire)


def receive_message(connection, state):
    wire = bytearray()
    timeout = connection.gettimeout() or 2
    deadline = time.monotonic() + timeout
    while len(wire) < CONTROL_LIMIT:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise socket.timeout("message deadline exceeded")
        connection.settimeout(remaining)
        part = connection.recv(1)
        if not part:
            raise ValueError("incomplete message")
        if part == b"\n":
            break
        wire.extend(part)
    else:
        raise ValueError("oversized message")
    connection.settimeout(timeout)
    message = json.loads(wire)
    payload, proof = message["payload"], message["proof"]
    if type(payload) is not dict or type(proof) is not str or not hmac.compare_digest(proof, signature(state, payload)):
        raise ValueError("unauthenticated message")
    return payload


def control_request(state, command):
    try:
        with socket.create_connection(("127.0.0.1", state["port"]), timeout=2) as connection:
            connection.settimeout(2)
            hello = receive_message(connection, state)
            if (hello.get("kind") != "hello" or hello.get("instance") != state["instance"]
                    or type(hello.get("challenge")) is not str):
                raise ValueError("wrong instance")
            nonce = secrets.token_hex(16)
            send_message(connection, state, {"command": command, "challenge": hello["challenge"], "nonce": nonce})
            answer = receive_message(connection, state)
            if (answer.get("instance") != state["instance"] or answer.get("nonce") != nonce
                    or answer.get("pid") != state["pid"] or answer.get("app_port") != state["app_port"]
                    or any(answer.get(key) != value for key, value in identity().items())
                    or answer.get("state") not in ("starting", "running", "stopping")):
                raise ValueError("wrong reply")
            return answer
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as error:
        raise RuntimeError("Instance ownership could not be verified: runtime control data is stale or the service is unavailable. No processes were affected.") from error


def lock_is_free():
    if not (data_directory() / ".launcher.lock").exists():
        return True
    try:
        with data_lock():
            return True
    except RuntimeError:
        return False


def manage(command):
    state = read_state()
    if state is None:
        if not lock_is_free():
            raise RuntimeError("The database is in use, but no managed instance was found. No processes were affected.")
        print("Helpdesk is stopped; no managed instance is running.")
        return 0
    answer = control_request(state, command)
    labels = {"starting": "is starting", "running": "is running", "stopping": "is stopping"}
    print(f"Helpdesk {labels[answer['state']]}: http://127.0.0.1:{answer['app_port']}; PID {answer['pid']}.", flush=True)
    if command == "status":
        return 0
    deadline = time.monotonic() + STOP_TIMEOUT
    while time.monotonic() < deadline:
        # The runtime releases this lock only after Uvicorn and control have stopped.
        if lock_is_free():
            current = read_state()
            if current is None or current["instance"] != state["instance"]:
                print("Helpdesk is stopped; the database was preserved and the lock was released.")
                return 0
        time.sleep(0.1)
    raise RuntimeError("Shutdown was requested, but completion has not been confirmed. Run status again; no process was forcibly terminated.")


def serve(port):
    import uvicorn

    with data_lock():
        available_port(port)
        server = uvicorn.Server(uvicorn.Config(
            "app.main:app", host="127.0.0.1", port=port, workers=1, proxy_headers=False,
            limit_concurrency=64, backlog=128, timeout_keep_alive=5, timeout_graceful_shutdown=5))
        finished = threading.Event()
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(8)
            listener.settimeout(0.2)
            state = {"version": 1, **identity(), "port": listener.getsockname()[1], "app_port": port,
                     "pid": os.getpid(), "instance": uuid.uuid4().hex, "token": secrets.token_hex(32)}

            def control_loop():
                while not finished.is_set():
                    try:
                        connection, _ = listener.accept()
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    with connection:
                        connection.settimeout(1)
                        try:
                            challenge = secrets.token_hex(32)
                            send_message(connection, state, {"kind": "hello", "instance": state["instance"], "challenge": challenge})
                            request = receive_message(connection, state)
                            if (request.get("challenge") != challenge or request.get("command") not in ("status", "stop")
                                    or type(request.get("nonce")) is not str or len(request["nonce"]) != 32):
                                continue
                            if request["command"] == "stop":
                                server.should_exit = True
                            phase = "stopping" if server.should_exit else ("running" if server.started else "starting")
                            send_message(connection, state, {**identity(), "instance": state["instance"], "pid": state["pid"],
                                         "app_port": port, "state": phase, "nonce": request["nonce"]})
                        except (OSError, ValueError, TypeError, KeyError, RecursionError):
                            continue

            def watch_parent():
                # EOF also requests shutdown if the launcher disappears unexpectedly.
                try:
                    while os.read(sys.stdin.fileno(), 1):
                        pass
                except OSError:
                    pass
                server.should_exit = True

            control_thread = threading.Thread(target=control_loop, daemon=True)
            parent_thread = threading.Thread(target=watch_parent, daemon=True)
            try:
                write_state(state)
                control_thread.start()
                parent_thread.start()
                print(f"Helpdesk: http://127.0.0.1:{port}; PID {os.getpid()}.\n"
                      "Stop: Ctrl+C or start.cmd stop / bash start.sh stop.\n"
                      "Check status from another terminal: start.cmd status / bash start.sh status.", flush=True)
                server.run()
            finally:
                finished.set()
                if control_thread.is_alive():
                    control_thread.join(timeout=2)
                clear_state(state)


def launch(port):
    environment = {**os.environ, "HELPDESK_DATA_DIR": str(data_directory())}
    child = subprocess.Popen([str(PYTHON), str(ROOT / "lab.py"), "_serve", "--port", str(port)],
                             cwd=ROOT, env=environment, stdin=subprocess.PIPE)
    try:
        return child.wait()
    except KeyboardInterrupt:
        pass
    finally:
        child.stdin.close()
        # Keep ownership until the server has really finished, even after repeated Ctrl+C.
        while child.poll() is None:
            try:
                child.wait(timeout=0.2)
            except (KeyboardInterrupt, subprocess.TimeoutExpired):
                continue
    return 0


def main():
    parser = argparse.ArgumentParser(description="Start and manage Helpdesk")
    parser.add_argument("command", choices=["start", "setup", "check", "reset", "status", "stop", "_serve"], nargs="?", default="start")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--yes", action="store_true", help="confirm resetting the sample data")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535.")
    try:
        if args.command in ("status", "stop"):
            return manage(args.command)
        check_python()
        check_directory(ROOT)
        if args.command == "_serve":
            serve(args.port)
            return 0
        if args.command == "check":
            if not PYTHON.exists():
                raise RuntimeError("The environment has not been prepared yet. Run setup.")
            versions = check_dependencies()
            check_directory(data_directory())
            print(f"Python {sys.version.split()[0]}; dependencies: {versions}")
            print(f"Data directory is accessible: {data_directory()}")
            print("Ready to start.")
            return 0
        setup()
        check_directory(data_directory())
        if args.command == "setup":
            print("The environment is ready. Use start to launch Helpdesk.")
            return 0
        if args.command == "reset":
            if not args.yes:
                answer = input("Replace the sample database and end all sessions? Type yes: ")
                if answer.strip().lower() != "yes":
                    print("Reset cancelled.")
                    return 0
            with data_lock():
                run([PYTHON, "-m", "app.seed", "--data-dir", data_directory(), "--seed", args.seed])
            return 0
        return launch(args.port)
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Action failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
