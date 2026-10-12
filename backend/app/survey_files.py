import csv
import io


def parse_survey_csv(content: bytes) -> list[tuple[float, float]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("Survey CSV must be UTF-8 encoded.") from error

    if not text.strip():
        raise ValueError("Survey file is empty.")

    try:
        rows = csv.reader(io.StringIO(text, newline=""), strict=True)
        coordinates: list[tuple[float, float]] = []
        for row_number, row in enumerate(rows, start=1):
            if row_number == 1 and [value.strip().lower() for value in row] == [
                "longitude",
                "latitude",
            ]:
                continue
            if len(row) != 2:
                raise ValueError(
                    f"Survey CSV row {row_number} must contain longitude and latitude."
                )
            try:
                longitude, latitude = (float(value.strip()) for value in row)
            except ValueError as error:
                raise ValueError(
                    f"Survey CSV row {row_number} must contain numeric coordinates."
                ) from error
            coordinates.append((longitude, latitude))
    except csv.Error as error:
        raise ValueError("Survey CSV is malformed.") from error

    return coordinates
