from app.legacy_main import companies, store


def main() -> None:
    companies.list()
    store.list()
    print("Seed data initialized.")


if __name__ == "__main__":
    main()
