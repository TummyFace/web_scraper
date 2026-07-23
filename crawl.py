import asyncio
import aiohttp
from bs4 import BeautifulSoup, Tag
from typing import TypedDict
from urllib.parse import urljoin, urlsplit


class PageData(TypedDict):
    url: str
    heading: str
    first_paragraph: str
    outgoing_links: list[str]
    image_urls: list[str]


def get_domain(url):
    return urlsplit(url).netloc


def normalize_url(url):
    parsed_url = urlsplit(url)
    return f"{parsed_url.netloc}{parsed_url.path}"


def get_heading_from_html(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    h_tag = soup.find("h1") or soup.find("h2")
    return h_tag.get_text(strip=True) if isinstance(h_tag, Tag) else ""


def get_first_paragraph_from_html(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    main_tag = soup.find("main")
    p_tag = main_tag.find("p") if isinstance(main_tag, Tag) else soup.find("p")
    return p_tag.get_text(strip=True) if isinstance(p_tag, Tag) else ""


def get_urls_from_html(html, base_url):
    soup = BeautifulSoup(html, "html.parser")
    urls = []

    for a_tag in soup.find_all("a"):
        href = a_tag.get("href")
        if href:
            urls.append(urljoin(base_url, href))

    return urls


def get_images_from_html(html, base_url):
    soup = BeautifulSoup(html, "html.parser")
    image_urls = []

    for img_tag in soup.find_all("img"):
        src = img_tag.get("src")
        if src:
            image_urls.append(urljoin(base_url, src))

    return image_urls


def extract_page_data(html: str, page_url: str) -> PageData:
    return {
        "url": page_url,
        "heading": get_heading_from_html(html),
        "first_paragraph": get_first_paragraph_from_html(html),
        "outgoing_links": get_urls_from_html(html, page_url),
        "image_urls": get_images_from_html(html, page_url),
    }


class AsyncCrawler:
    def __init__(self, base_url, max_concurrency=1, max_pages=100):
        self.base_url = base_url
        self.base_domain = get_domain(base_url)
        self.page_data = {}
        self.lock = asyncio.Lock()
        self.max_concurrency = max_concurrency
        self.max_pages = max_pages
        self.should_stop = False
        self.all_tasks = set()
        self.semaphore = asyncio.Semaphore(max_concurrency)
        self.session = None

    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.session.close()

    async def add_page_visit(self, normalized_url):
        async with self.lock:
            if self.should_stop:
                return False

            if normalized_url in self.page_data:
                return False

            if len(self.page_data) >= self.max_pages:
                self.should_stop = True
                print("Reached maximum number of pages to crawl.")
                current_task = asyncio.current_task()
                for task in list(self.all_tasks):
                    if task is not current_task:
                        task.cancel()
                return False

            self.page_data[normalized_url] = {
                "url": normalized_url,
                "heading": "",
                "first_paragraph": "",
                "outgoing_links": [],
                "image_urls": [],
            }
            return True

    async def get_html(self, url):
        if self.session is None:
            raise RuntimeError("crawler session is not open")

        async with self.session.get(
            url, headers={"User-Agent": "BootCrawler/1.0"}
        ) as response:
            response.raise_for_status()

            content_type = response.headers.get("content-type", "")
            if "text/html" not in content_type.lower():
                raise ValueError(f"expected HTML response, got {content_type}")

            return await response.text()

    async def crawl_page(self, current_url=None):
        current_task = asyncio.current_task()

        try:
            if self.should_stop:
                return

            if current_url is None:
                current_url = self.base_url

            if get_domain(current_url) != self.base_domain:
                return

            normalized_url = normalize_url(current_url)
            is_new_page = await self.add_page_visit(normalized_url)
            if not is_new_page:
                return

            print(f"crawling: {current_url}")
            async with self.semaphore:
                html = await self.get_html(current_url)

            extracted_page_data = extract_page_data(html, current_url)
            async with self.lock:
                self.page_data[normalized_url] = extracted_page_data

            tasks = []
            for url in get_urls_from_html(html, current_url):
                if self.should_stop:
                    break
                task = asyncio.create_task(self.crawl_page(url))
                self.all_tasks.add(task)
                tasks.append(task)

            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            if current_task in self.all_tasks:
                self.all_tasks.remove(current_task)

    async def crawl(self):
        await self.crawl_page(self.base_url)
        return self.page_data


async def crawl_site_async(base_url, max_concurrency=1, max_pages=100):
    async with AsyncCrawler(base_url, max_concurrency, max_pages) as crawler:
        return await crawler.crawl()
