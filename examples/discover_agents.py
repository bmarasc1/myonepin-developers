from __future__ import annotations

from myonepin import MyOnePin


def main() -> None:
    client = MyOnePin()
    result = client.pins.current(audience="ai_agents", sort="newest")
    print(result)


if __name__ == "__main__":
    main()
