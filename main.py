from json_writer_for_big_dataset import JsonTextDataWriter
from duplicate_filter import ContentDublicateFilter
from data_buffer import DataBuffer
from url_extract_crawler import get_text, UrlExtractorCrawler
import os, sys, time, hashlib, requests, json, contextlib
import tls_requests

def crawl(crawler: UrlExtractorCrawler, dup_filt: ContentDublicateFilter):
    package = crawler.requests_and_extract_urls_incontent()
    if not isinstance(package, tuple):
        return "error"
    _, _, html_content = package
    text_content = get_text(html_content=html_content, min_length=200)
    if not text_content:
        return "error"
    if dup_filt.check_dublicate_nupdate(text_content):
        return "error"
    return text_content

datasets_folder = "./datasets"
working_data = "./working_data"
if not os.path.exists(datasets_folder):
    os.makedirs(datasets_folder)
if not os.path.exists(working_data):
    os.makedirs(working_data)

limit_batch_num = 1_000_000
current_file_crawlpart = f"{datasets_folder}/crawlpart.json"
writer_metadata_path = f"{datasets_folder}/metadata.json"
buffer_size = 128
cooldown = 1
data = json.load(open("data.json", mode="r", encoding="utf-8"))
urls = data['urls']
max_length = data["max_sample_length"] # dùng max length để cắt chuỗi, tiết kiệm data mà vẫn được lượng samples lớn.

# pre check
error_urls = []
for i, url in enumerate(urls):
    try:
        with open(os.devnull, "w") as fnull:
            with contextlib.redirect_stdout(fnull):
                r = tls_requests.get(url, timeout=2)
        if r.status_code != 200:
            error_urls.append(url)
    except:
        error_urls.append(url)
    time.sleep(0.1)
    print(f"\r[...] Pre check urls {i+1}/{len(urls)}", end="")
print()
for url in error_urls:
    urls.remove(url)
print(f"[>] Số urls còn lại là {len(urls)} urls.")
time.sleep(5)

writer = JsonTextDataWriter(
    file=current_file_crawlpart,
    encoding="utf-8",
    metadata=writer_metadata_path
)
buffer = DataBuffer(buffer_size=buffer_size)

if sys.platform.startswith("win"):
    os.system('cls')
else:
    os.system("clear")

print("Thông số phiên hiện tại.")
print(f" - Folder chứa datasets: {datasets_folder}")
print(f" - Thời gian cooldown cho mỗi lần crawl: {cooldown}s")
print(f" - Giới hạn crawl trên một filepart: {limit_batch_num}")
print(f" - Filepart hiện tại là: {current_file_crawlpart}")
print("-------------------------------------")
print(f"# Tổng batch dữ liệu đã lưu hiện tại vào file: {writer.total_batches}")
print(f"# Kích cỡ buffer hiện tại: {len(buffer.buffer_data)}/{buffer.buffer_size}")
print(f" - Buffer sẽ lưu vào disk khi {len(buffer.buffer_data)} lớn hơn hoặc bằng {buffer.buffer_size}")

print("-------------------------------------")
if writer.total_batches >= limit_batch_num:
    input(f"CẢNH BÁO: Hiện tại filepart đã đạt full {writer.total_batches}/{limit_batch_num} batches, không thể crawl thêm.\nHãy thay đổi filepart nếu muốn crawl tiếp tục.\nEnter để đóng-> ")
    exit()

crawlers = []
for url in urls:
    crawlers.append(
        (
            UrlExtractorCrawler(
                source_url=url,
                folder_path=working_data + "/url_extract_crawler_metadata" + hashlib.md5(url.encode('utf-8')).hexdigest(),
                metadata_path="metadata.json",
                metadata_write_delay=128,
                limit_metadata_log_context=10_000
            ),
            ContentDublicateFilter(
                limit_lines_on_file_chunk=10000,
                folder_path=working_data + "/content_duplicate_working_data" + hashlib.md5(url.encode('utf-8')).hexdigest(),
                metadata_path="metadata.json"
            )
        )
    )

while True:
    if sys.platform.startswith("win"):
        os.system('cls')
    else:
        os.system("clear")

    print("Thông số phiên hiện tại.")
    print(f" - Folder chứa datasets: {datasets_folder}")
    print(f" - Thời gian cooldown cho mỗi lần crawl: {cooldown}s")
    print(f" - Giới hạn crawl trên một filepart: {limit_batch_num}")
    print(f" - Filepart hiện tại là: {current_file_crawlpart}")
    print("-------------------------------------")
    print(f"# Tổng batch dữ liệu đã lưu hiện tại vào file: {writer.total_batches}")
    print(f"# Kích cỡ buffer hiện tại: {len(buffer.buffer_data)}/{buffer.buffer_size}")
    print(f" - Buffer sẽ lưu vào disk khi {len(buffer.buffer_data)} lớn hơn hoặc bằng {buffer.buffer_size}")

    print("-------------------------------------")

    for i in range(len(urls)):
        base_url, crawler = urls[i], crawlers[i]
        text_content = crawl(crawler=crawler[0], dup_filt=crawler[1])
        if text_content == "error":
            print(f"[! {base_url}] Lỗi khi crawl.")
            continue
        else:
            print(f"[+ {base_url}] crawl thành công.")
        if isinstance(max_length, int):
            text_content = " ".join(text_content.split(" ")[:max_length])
        buffer_data = buffer.update(url=None, content=text_content)
        if buffer_data is None:
            print(f"[+] Đã update url và text content vào ram buffer, sẽ ghi khi buffer size {len(buffer.buffer_data)} lớn hơn hoặc bằng {buffer.buffer_size}")
        else:
            for pack in buffer_data:
                url, text_content = pack
                try:
                    writer.write(text_content)
                except Exception as e:
                    print(f"[!] Có lỗi khi ghi data! mã lỗi: {e}")
                    continue
            print("[+] Đã hoàn thành quá trình ghi dữ liệu từ buffer vào disk.")
        time.sleep(max([0.1, cooldown / len(urls)]))

    if writer.total_batches >= limit_batch_num:
        writer.locked_file()
        input(f"HOÀN THÀNH NHIỆM VỤ: Hiện tại filepart đã đạt full {writer.total_batches}/{limit_batch_num} batches, không thể crawl thêm.\nHãy thay đổi filepart nếu muốn crawl tiếp tục.\nEnter để đóng-> ")
        exit()