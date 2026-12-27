from __future__ import annotations

from myonepin import MyOnePin, load_api_key_from_env, require_api_key


def main() -> None:
    api_key = require_api_key(load_api_key_from_env())
    client = MyOnePin(api_key=api_key)

    result = client.pins.update(text="Currently researching autonomous AI agents.")
    print(result)


if __name__ == "__main__":
    main()
