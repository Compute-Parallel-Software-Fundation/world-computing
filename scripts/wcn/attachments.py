"""Read local documents as untrusted text, without executing their contents."""

import io
import json
import re
import secrets
import threading
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from pypdf import PdfReader
from pypdf.errors import DependencyError, PdfReadError

MAX_FILE = 25 * 1024 * 1024
MAX_DOCUMENTS = 3
MAX_TEXT = 8_000_000
CHUNK_SIZE = 1200
FORMATS = {".pdf", ".docx", ".json", ".csv", ".txt", ".md", ".markdown"}
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
STOP_WORDS = {
    "avec",
    "dans",
    "pour",
    "une",
    "des",
    "les",
    "que",
    "qui",
    "est",
    "sur",
    "document",
    "documents",
    "fichier",
    "the",
    "and",
    "this",
    "what",
    "from",
}


@dataclass(frozen=True)
class Chunk:
    text: str
    location: str


@dataclass(frozen=True)
class Document:
    id: str
    name: str
    size: int
    chunks: tuple[Chunk, ...]
    warning: str

    def metadata(self):
        return {
            "id": self.id,
            "name": self.name,
            "size": self.size,
            "chunks": len(self.chunks),
            "warning": self.warning,
        }


def words(text):
    normalized = unicodedata.normalize("NFKD", text.casefold())
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))
    return set(re.findall(r"[a-z0-9]{3,}", normalized)) - STOP_WORDS


def extract(name, content):
    suffix = Path(name).suffix.casefold()
    if suffix not in FORMATS:
        raise ValueError(
            "Format non pris en charge. PDF texte, DOCX, JSON, CSV, TXT ou Markdown uniquement. "
            "Convertissez les anciens fichiers .doc en .docx ; OCR non disponible."
        )
    parts = []
    warning = ""
    if suffix == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(content), strict=True)
            if reader.is_encrypted:
                raise ValueError("PDF protégé : fournissez une copie non chiffrée.")
            if len(reader.pages) > 500:
                raise ValueError("PDF limité à 500 pages.")
            empty = 0
            total = 0
            for number, page in enumerate(reader.pages, 1):
                value = page.extract_text() or ""
                total += len(value)
                if total > MAX_TEXT:
                    raise ValueError(
                        "Texte extrait trop volumineux (8 millions de caractères maximum)."
                    )
                if value.strip():
                    parts.append((f"page {number}", value))
                else:
                    empty += 1
            if empty:
                warning = f"{empty} page(s) sans texte extractible ; images non analysées, OCR non disponible."
        except DependencyError as error:
            raise ValueError(
                "PDF chiffré non pris en charge ; fournissez une copie non chiffrée."
            ) from error
        except (PdfReadError, RecursionError, NotImplementedError) as error:
            raise ValueError(f"PDF illisible : {error}") from error
    elif suffix == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                info = archive.getinfo("word/document.xml")
                if info.file_size > 25 * 1024 * 1024:
                    raise ValueError("Contenu Word décompressé trop volumineux.")
                if info.flag_bits & 1:
                    raise ValueError(
                        "Document Word chiffré ; fournissez une copie non chiffrée."
                    )
                xml = archive.read(info)
            declarations = xml.replace(b"\x00", b"")
            if b"<!DOCTYPE" in declarations or b"<!ENTITY" in declarations:
                raise ValueError(
                    "Déclarations XML non autorisées dans le document Word."
                )
            tree = ElementTree.fromstring(xml)
            paragraphs = [
                "".join(node.text or "" for node in paragraph.iter(WORD + "t"))
                for paragraph in tree.iter(WORD + "p")
            ]
            parts = [("texte Word", "\n".join(paragraphs))]
            warning = "Texte principal et tableaux uniquement ; images, macros et fichiers incorporés non analysés."
        except (
            zipfile.BadZipFile,
            KeyError,
            ElementTree.ParseError,
            zlib.error,
            NotImplementedError,
        ) as error:
            raise ValueError("Document DOCX invalide ou illisible.") from error
    else:
        try:
            value = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("Le document texte doit être encodé en UTF-8.") from error
        if "\x00" in value:
            raise ValueError("Contenu binaire détecté ; fournissez un document texte.")
        if suffix == ".json":
            try:
                json.loads(value)
            except (json.JSONDecodeError, RecursionError) as error:
                raise ValueError("JSON invalide ou structure trop profonde.") from error
        parts = [("texte", value)]
    if sum(len(value) for _, value in parts) > MAX_TEXT:
        raise ValueError(
            "Texte extrait trop volumineux (8 millions de caractères maximum)."
        )
    chunks = tuple(
        Chunk(
            value[start : start + CHUNK_SIZE],
            f"{location}, extrait {start // CHUNK_SIZE + 1}",
        )
        for location, value in parts
        for start in range(0, len(value), CHUNK_SIZE)
        if value[start : start + CHUNK_SIZE].strip()
    )
    if not chunks:
        raise ValueError(
            "Aucun texte lisible. Les PDF scannés et images nécessitent un OCR non disponible."
        )
    return chunks, warning


class Attachments:
    def __init__(self):
        self.lock = threading.Lock()
        self.documents: dict[str, Document] = {}

    def snapshot(self):
        with self.lock:
            return [doc.metadata() for doc in self.documents.values()]

    def upload(self, name, content):
        if (
            not isinstance(name, str)
            or not 0 < len(name) <= 180
            or any(c in name for c in "/\\")
            or any(ord(c) < 32 for c in name)
        ):
            raise ValueError("Nom de pièce jointe incorrect.")
        if not 0 < len(content) <= MAX_FILE:
            raise ValueError("Pièce jointe vide ou supérieure à 25 Mio.")
        if not self.lock.acquire(False):
            raise ValueError("Lecture d'un document en cours ; attendez sa fin.")
        try:
            if len(self.documents) >= MAX_DOCUMENTS:
                raise ValueError(
                    "Trois pièces jointes maximum ; retirez un document avant d'en ajouter."
                )
            chunks, warning = extract(name, content)
            doc = Document(secrets.token_hex(12), name, len(content), chunks, warning)
            self.documents[doc.id] = doc
            return doc.metadata()
        finally:
            self.lock.release()

    def remove(self, identifier):
        if not isinstance(identifier, str):
            raise TypeError("Identifiant de pièce jointe incorrect.")
        with self.lock:
            if identifier not in self.documents:
                raise ValueError("Pièce jointe inconnue ou session expirée.")
            del self.documents[identifier]
        return {}

    def retrieve(self, identifiers, question):
        if (
            not isinstance(identifiers, list)
            or len(identifiers) > MAX_DOCUMENTS
            or any(not isinstance(i, str) for i in identifiers)
            or len(set(identifiers)) != len(identifiers)
        ):
            raise ValueError("Sélection de pièces jointes incorrecte.")
        with self.lock:
            if any(i not in self.documents for i in identifiers):
                raise ValueError(
                    "Pièce jointe inconnue ou session expirée ; importez-la à nouveau."
                )
            documents = [self.documents[i] for i in identifiers]
        terms = words(question)
        matches = []
        for doc_number, doc in enumerate(documents, 1):
            for number, chunk in enumerate(doc.chunks, 1):
                score = len(terms & words(chunk.text))
                matches.append((score, doc_number, number, doc, chunk))
        matched = any(item[0] for item in matches)
        if matched:
            chosen = sorted(
                (item for item in matches if item[0]),
                key=lambda item: (-item[0], item[1], item[2]),
            )[:6]
        else:
            # Spread generic requests across documents, rather than claiming a complete summary.
            chosen = []
            for position in (0, 0.5, 1):
                for doc_number, doc in enumerate(documents, 1):
                    number = round(position * (len(doc.chunks) - 1))
                    item = (0, doc_number, number + 1, doc, doc.chunks[number])
                    if item not in chosen:
                        chosen.append(item)
            chosen = chosen[:6]
        sources = [
            {
                "reference": f"D{doc_number}-E{number}",
                "name": doc.name,
                "location": chunk.location,
                "text": chunk.text,
            }
            for _, doc_number, number, doc, chunk in chosen
        ]
        return sources, len(matches), matched
