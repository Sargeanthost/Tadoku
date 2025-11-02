import tomllib
import argparse
from pathlib import Path
import httpx
from lxml import html
from dataclasses import dataclass
from urllib.parse import urlparse
from email.message import Message
from time import sleep


@dataclass
class Book:
    level: str
    link: str


class TadokuDownloader:
    def __init__(self, should_not_archive: bool, tadoku_url: str, save_path: str):
        self.index_url = tadoku_url
        self.pdf_param = {"kind": "050"}

        if should_not_archive:
            self.should_archive = False
        else:
            self.should_archive = True
        self._init_saveoff(save_path)

        self.client = httpx.Client(
            headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
            },
            timeout=10.0,
        )

    def _init_saveoff(self, save_path: str):
        self.root_save_path = Path(save_path).expanduser().resolve()
        if not self.root_save_path.exists():
            self.root_save_path.mkdir(parents=True, exist_ok=True)
        self.archive_file = self.root_save_path / "archive.txt"
        # prevent file from being made since user wouldn't expect the file if they aren't archiving
        if self.should_archive:
            self.archive_file.touch()

    def _get_num_pages(self) -> int:
        resp = self.client.get(self.index_url, params=self.pdf_param)
        resp.raise_for_status()

        tree = html.fromstring(resp.text)
        nav_node = tree.xpath(
            '//div[not(@style)]/div[@class="wp-pagenavi"]/span[@class="pages"]'
        )
        if not nav_node:
            raise Exception("Not able to paginate")
        nav_node = nav_node[0]
        assert isinstance(nav_node, html.HtmlElement)
        span_text = nav_node.text
        if not span_text:
            raise Exception("Not able to paginate")

        pages = int(span_text.split("/")[-1].strip())
        if pages < 1:
            raise Exception("Not able to paginate")
        return pages

    def _get_book_links(self, page: str):
        tree = html.fromstring(page)
        book_paths: list[html.HtmlElement] = tree.xpath(
            '//section[@id="results"]/div[@class="row"][2]/div'
        )
        if not book_paths:
            raise Exception("Unable to parse books from a page")
        books = []
        for book in book_paths:
            level_el = book.xpath(
                './div[@class="bl-icons"]//a[contains(@title,"Level")]'
            )
            link_el = book.xpath('./div[@class="bl-thumb"]/a')

            if not link_el or not level_el:
                print("A book did not have a pdf available")
                continue

            level = level_el[0].attrib["title"].strip()
            link = link_el[0].attrib["href"].strip()
            books.append(Book(level, link))
        return books

    def _get_books_by_level(self):
        books = []

        for page in range(1, self._get_num_pages() + 1):
            print(f"Getting books from page {page}")
            slug = f"page/{page}/"
            url = self.index_url + slug
            resp = self.client.get(url, params=self.pdf_param)
            resp.raise_for_status()
            books.extend(self._get_book_links(resp.text))

        return books

    def _get_suggested_filename(self, response: httpx.Response) -> str | None:
        content_disposition = response.headers.get("Content-Disposition")

        if content_disposition:
            msg = Message()
            msg["Content-Disposition"] = content_disposition

            filename = msg.get_param("filename*", header="Content-Disposition")
            if filename is None:
                filename = msg.get_param("filename", header="Content-Disposition")

            if filename:
                return filename.strip("\"'")

        final_url_path = urlparse(str(response.url)).path
        if final_url_path:
            path_filename = Path(final_url_path).name
            bad_chars = r'<>:"/|?\*'
            trans_table = str.maketrans(bad_chars, "_" * len(bad_chars))
            if path_filename:
                return path_filename.translate(trans_table)

        return None

    def _save(self, books: list[Book]):
        def get_pdf_link(page: str):
            """Gets a book link from a book's page"""
            tree = html.fromstring(page)
            tag = tree.xpath(
                '//div[@class="bd-lookinside-pdf"]//li/a[contains(@href, "uploads")]'
            )
            if not tag:
                return None
            tag = tag[0]
            assert isinstance(tag, html.HtmlElement)
            return tag.attrib["href"]

        def save_logging(pdf_link: str, level: str):
            if pdf_link in self.archive_file.read_text():
                return
            save_no_logging(pdf_link, level)
            with open(self.archive_file, "a") as f:
                f.write(pdf_link + "\n")

        def save_no_logging(pdf_link: str, level: str):
            with self.client.stream("GET", pdf_link, timeout=60.0) as resp:
                resp.raise_for_status()
                print(f"GETting {pdf_link}")
                filename = self._get_suggested_filename(resp)
                if filename is None:
                    print(f"Could not save {resp.request.url}.")
                    return
                parent_dir = self.root_save_path / level
                parent_dir.mkdir(parents=True, exist_ok=True)
                filename = parent_dir / filename
                with open(filename, "wb+") as f:
                    for chunk in resp.iter_bytes():
                        f.write(chunk)
                print(f"Saved {filename}")

        book_len = len(books)
        print(f"Found {book_len} books")
        for idx, book in enumerate(books):
            print(f"Processing book {idx + 1} of {book_len}")
            resp = self.client.get(book.link)
            resp.raise_for_status()
            pdf_link = get_pdf_link(resp.text)
            if not pdf_link:
                # Not adding to archive because what if the book becomes available in the future?
                print(f"Not able to find PDF link for {book}")
                continue
            pdf_link = pdf_link.strip()
            sleep(0.5)
            if self.should_archive:
                save_logging(pdf_link, book.level)
            else:
                save_no_logging(pdf_link, book.level)

    def download(self):
        print("Initiating download")
        books = self._get_books_by_level()
        self._save(books)
        print("Finished download")


def main():
    with open("config.toml", "rb") as f:
        config = tomllib.load(f)

    parser = argparse.ArgumentParser(
        usage="CLI tool to PDF versions of the free Tadoku graded readers"
    )
    parser.add_argument("-n", "--no-archive", action="store_true")
    parser.add_argument("-t", "--tadoku-url", default=config["app"].get("tadoku_url"))
    parser.add_argument("-s", "--save-path", default=config["app"].get("save_path"))
    args = parser.parse_args()

    downloader = TadokuDownloader(args.no_archive, args.tadoku_url, args.save_path)
    downloader.download()


if __name__ == "__main__":
    main()
