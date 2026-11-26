"""Read-only, sanitized structure sampler for gateway telemetry.

Usage: python3 dev/sample_gateway.py GATEWAY_HOST [PORT] [SECONDS]
Requires aiomqtt. Prints key paths, value types and numeric counter values only.
String values are never printed (they may contain serial numbers); their length is.
"""

import asyncio
import json
import sys
import time

import aiomqtt

COUNTER_KEYS = {"accum", "delta", "total"}


def walk(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from walk(value, f"{path}.{key}" if path else key)
    elif isinstance(node, list):
        yield path, f"list[{len(node)}]"
    elif isinstance(node, str):
        yield path, f"str(len={len(node)})"
    elif isinstance(node, bool):
        yield path, "bool"
    elif isinstance(node, (int, float)):
        shown = node if path.rsplit(".", 1)[-1] in COUNTER_KEYS else "number"
        yield path, shown


async def main(host, port, seconds):
    deadline = time.monotonic() + seconds
    async with aiomqtt.Client(host, port=port, clean_session=True) as client:
        await client.subscribe("ems/#", qos=0)
        async for message in client.messages:
            if time.monotonic() > deadline:
                return
            try:
                data = json.loads(message.payload)
            except ValueError:
                continue
            print(f"--- {message.topic} retained={message.retain} t={int(time.time())}")
            for path, shown in walk(data):
                if ".microInverter" not in path:
                    print(f"{path}: {shown}")


if __name__ == "__main__":
    args = sys.argv[1:]
    asyncio.run(
        asyncio.wait_for(
            main(
                args[0],
                int(args[1]) if len(args) > 1 else 1883,
                int(args[2]) if len(args) > 2 else 300,
            ),
            timeout=(int(args[2]) if len(args) > 2 else 300) + 30,
        )
    )
