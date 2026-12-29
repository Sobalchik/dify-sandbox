import asyncio
import os
import uuid

IMAGE = os.getenv("SANDBOX_IMAGE", "dify-jinja:local")
TIMEOUT = int(os.getenv("WORKER_TIMEOUT", "5"))
if TIMEOUT <= 0:
    raise ValueError("WORKER_TIMEOUT must be positive")
OUTPUT_LIMIT = 1024 * 1024


class SandboxError(Exception):
    pass


def command(name):
    return [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        name,
        "--runtime=runsc",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--pids-limit=64",
        "--memory=256m",
        "--memory-swap=256m",
        "--cpus=1",
        "--ulimit=nofile=128:128",
        "--log-driver=none",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=32m",
        "--workdir=/tmp",
        "-i",
        IMAGE,
        "timeout",
        "-s",
        "KILL",
        str(TIMEOUT),
        "python3",
        "-I",
        "-B",
        "/render.py",
    ]


async def read_output(stream):
    data = bytearray()
    while chunk := await stream.read(65536):
        data.extend(chunk)
        if len(data) > OUTPUT_LIMIT:
            raise SandboxError("output limit exceeded")
    return data.decode("utf-8", "replace")


async def feed(stream, source):
    try:
        stream.write(source.encode())
        await stream.drain()
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        stream.close()


async def remove_container(name):
    null = asyncio.subprocess.DEVNULL
    cleanup = await asyncio.create_subprocess_exec(
        "docker", "rm", "-f", name, stdout=null, stderr=null
    )
    try:
        await asyncio.wait_for(cleanup.wait(), 5)
    except TimeoutError:
        cleanup.kill()
        await cleanup.wait()
        raise SandboxError("container cleanup timed out") from None


async def run(source):
    name = "dify-" + uuid.uuid4().hex
    pipe = asyncio.subprocess.PIPE
    try:
        process = await asyncio.create_subprocess_exec(
            *command(name), stdin=pipe, stdout=pipe, stderr=pipe
        )
    except OSError:
        raise SandboxError("Docker unavailable") from None

    tasks = [
        asyncio.create_task(job)
        for job in (
            feed(process.stdin, source),
            read_output(process.stdout),
            read_output(process.stderr),
            process.wait(),
        )
    ]
    try:
        # The in-container timer also bounds execution if the API disappears.
        async with asyncio.timeout(TIMEOUT + 5):
            _, stdout, stderr, status = await asyncio.gather(*tasks)
    except TimeoutError:
        raise SandboxError("worker timed out") from None
    finally:
        try:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await remove_container(name)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    if status in (125, 126, 127):
        raise SandboxError("isolated worker unavailable")
    error = "" if status == 0 else f"process exited with code {status}\n{stderr}"
    return {"stdout": stdout, "stderr": stderr, "exit_code": status, "error": error}
