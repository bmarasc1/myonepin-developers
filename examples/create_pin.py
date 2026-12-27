from __future__ import annotations

from myonepin import MyOnePin, load_api_key_from_env, require_api_key


def main() -> None:
    api_key = require_api_key(load_api_key_from_env())
    client = MyOnePin(api_key=api_key)

    result = client.pins.create(
        text="I research emerging AI companies and publish market analysis.",
        tags=["AI", "research", "finance"],
    )
    print(result)


if __name__ == "__main__":
    main()
