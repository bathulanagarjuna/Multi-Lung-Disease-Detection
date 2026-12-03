
import json
import os
import urllib.request
import urllib.error

# Official Figshare collection
API = "https://api.figshare.com/v2/collections/5129081/articles"

# Download location
DEST = os.path.join("data", "raw", "COVID-CT-MD")
os.makedirs(DEST, exist_ok=True)

HEADERS = {
    "User-Agent": "LungDiseaseResearch/1.0"
}


def get_json(url):
    request = urllib.request.Request(url, headers=HEADERS)

    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def download_file(file_info):
    name = os.path.basename(file_info["name"])
    path = os.path.join(DEST, name)
    download_url = file_info["download_url"]
    expected_size = file_info["size"]

    existing_size = (
        os.path.getsize(path) if os.path.exists(path) else 0
    )

    if existing_size == expected_size:
        print(f"Already complete: {name}")
        return

    headers = HEADERS.copy()

    if existing_size > 0:
        headers["Range"] = f"bytes={existing_size}-"
        print(
            f"\nResuming {name} from "
            f"{existing_size / (1024 ** 3):.2f} GB"
        )
    else:
        print(f"\nStarting download: {name}")

    request = urllib.request.Request(
        download_url,
        headers=headers
    )

    try:
        with urllib.request.urlopen(
            request, timeout=120
        ) as response:

            if existing_size > 0 and response.status == 206:
                mode = "ab"
            else:
                mode = "wb"
                existing_size = 0

                if response.status != 200:
                    raise Exception(
                        f"Unexpected HTTP status: {response.status}"
                    )

            downloaded = existing_size

            with open(path, mode) as output:
                while True:
                    chunk = response.read(1024 * 1024)

                    if not chunk:
                        break

                    output.write(chunk)
                    downloaded += len(chunk)

                    percentage = (
                        downloaded / expected_size
                    ) * 100

                    print(
                        f"\r{name}: {percentage:.1f}% "
                        f"({downloaded / (1024 ** 3):.2f} GB)",
                        end="",
                        flush=True
                    )

        print()

        actual_size = os.path.getsize(path)

        if actual_size == expected_size:
            print(f"Completed: {name}")
        else:
            print(
                f"Incomplete: {name}. "
                f"Downloaded {actual_size} bytes of "
                f"{expected_size} bytes."
            )

    except Exception as error:
        print(f"\nDownload interrupted: {name}")
        print("Reason:", error)
        print("Run the script again to retry/resume.")


def main():
    print("Connecting to official Figshare collection...")

    articles = get_json(API)

    files = []

    for article in articles:
        details = get_json(
            f"https://api.figshare.com/v2/articles/{article['id']}"
        )

        for file_info in details.get("files", []):
            files.append(file_info)

    if not files:
        print("No downloadable files found.")
        return

    total_size = sum(file["size"] for file in files)

    print(f"\nFound {len(files)} files.")
    print(f"Total size: {total_size / (1024 ** 3):.2f} GB")

    # Safety check for available storage
    free_space = os.statvfs(DEST).f_bavail * os.statvfs(DEST).f_frsize \
        if hasattr(os, "statvfs") else None

    if total_size > 50 * 1024 ** 3:
        print("Download stopped: exceeds 50 GB safety limit.")
        return

    for index, file_info in enumerate(files, 1):
        print(f"\nFile {index}/{len(files)}")
        download_file(file_info)

    print("\nDownload process finished.")
    print("Files saved in:", DEST)


if __name__ == "__main__":
    main()
