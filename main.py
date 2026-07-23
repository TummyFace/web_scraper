import asyncio
import sys

from crawl import crawl_site_async
from json_report import write_json_report


def parse_positive_int(value, name):
    try:
        parsed_value = int(value)
    except ValueError:
        print(f"{name} must be an integer")
        sys.exit(1)

    if parsed_value < 1:
        print(f"{name} must be greater than 0")
        sys.exit(1)

    return parsed_value


async def main_async():
    if len(sys.argv) < 2:
        print("no website provided")
        sys.exit(1)

    if len(sys.argv) > 4:
        print("too many arguments provided")
        sys.exit(1)

    base_url = sys.argv[1]
    max_concurrency = (
        parse_positive_int(sys.argv[2], "max_concurrency")
        if len(sys.argv) >= 3
        else 1
    )
    max_pages = (
        parse_positive_int(sys.argv[3], "max_pages")
        if len(sys.argv) >= 4
        else 100
    )

    print(f"starting crawl of: {base_url}")
    page_data = await crawl_site_async(base_url, max_concurrency, max_pages)
    write_json_report(page_data)

    print(f"pages found: {len(page_data)}")


if __name__ == "__main__":
    asyncio.run(main_async())
