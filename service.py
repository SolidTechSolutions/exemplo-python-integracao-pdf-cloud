"""
[EN]    Service that signs PDF (PAdES) documents using a cloud HSM certificate.
        Calls the SolidSign API endpoint: POST /solidsign/dsig/pdf/sign-hsm-cloud

[PT-BR] Serviço que assina documentos PDF (PAdES) usando certificado em nuvem (HSM).
        Chama o endpoint da API SolidSign: POST /solidsign/dsig/pdf/sign-hsm-cloud
"""

import io
import json
import logging
import os
import time
import zipfile
from pathlib import Path
from typing import List, Optional, Tuple

import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)


def _index_field_configs(data: dict) -> None:
    """
    [EN]    Converts non-indexed visual-signature config keys into INDEXED params
            (signatureFieldConfig[0], [1], ...). The SolidSign API expects, e.g.,
            signatureFieldConfig[0]={...} per document, NOT signatureFieldConfig=[{...}] —
            otherwise the field is ignored and the visual stamp never appears.
    [PT-BR] Converte chaves de config de assinatura visual (sem índice) em parâmetros INDEXADOS
            (signatureFieldConfig[0], [1], ...). A API espera signatureFieldConfig[0]={...}
            por documento, e NÃO signatureFieldConfig=[{...}] — senão o campo é ignorado
            e o carimbo visual nunca aparece.
    """
    for key in ("signatureFieldConfig", "signatureTextConfig", "signatureQrCodeConfig"):
        raw = data.pop(key, None)
        if not raw:
            continue
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            data[f"{key}[0]"] = raw
            continue
        items = parsed if isinstance(parsed, list) else [parsed]
        for i, item in enumerate(items):
            data[f"{key}[{i}]"] = item if isinstance(item, str) else json.dumps(item)


class PdfCloudService:

    def __init__(self):
        self.base_url = os.getenv("SOLIDSIGN_API_BASE_URL", "").rstrip("/")
        self.authorization = os.getenv("SOLIDSIGN_API_AUTHORIZATION", "")
        self.cloud_credentials = os.getenv("SOLIDSIGN_CLOUD_CREDENTIALS", "")
        self.profile = os.getenv("SOLIDSIGN_SIG_PROFILE", "ADRB")
        self.hash_algorithm = os.getenv("SOLIDSIGN_SIG_HASH_ALGORITHM", "SHA256")
        self.policy_version = os.getenv("SOLIDSIGN_SIG_POLICY_VERSION", "")
        self.sig_field_measurement_unit = os.getenv("SOLIDSIGN_SIG_FIELD_MEASUREMENT_UNIT", "PIXELS")
        self.signature_field_config = os.getenv("SOLIDSIGN_SIG_FIELD_CONFIG", "")
        self.reason = os.getenv("SOLIDSIGN_SIG_REASON", "")
        self.location = os.getenv("SOLIDSIGN_SIG_LOCATION", "")
        self.contact = os.getenv("SOLIDSIGN_SIG_CONTACT", "")
        raw_paths = os.getenv("SOLIDSIGN_SIG_IMAGE_PATHS", "")
        self.signature_image_paths = [p.strip() for p in raw_paths.split(",") if p.strip()]

    # ─── Batch endpoint (reads from local folder, properties used) ────────────

    def sign_with_cloud(self, pdf_files: List[Path], output_dir: str) -> Optional[str]:
        """
        [EN]    Signs the given PDF files using a cloud HSM and returns the path of the output ZIP.
        [PT-BR] Assina os PDFs informados via HSM em nuvem e retorna o caminho do ZIP de saída.
        """
        logger.info("Starting PAdES Cloud signing for %d PDF(s).", len(pdf_files))
        sign_url = self.base_url + "/solidsign/dsig/pdf/sign-hsm-cloud"
        headers = {"Authorization": self.authorization}

        files: dict = {}
        opened = []
        try:
            for i, pdf in enumerate(pdf_files):
                f = open(pdf, "rb")
                opened.append(f)
                files[f"document[{i}]"] = (pdf.name, f, "application/pdf")

            for i, img_path in enumerate(self.signature_image_paths):
                img = Path(img_path)
                if img.exists():
                    f = open(img, "rb")
                    opened.append(f)
                    files[f"signatureImage[{i}]"] = (img.name, f, "image/jpeg")

            data = {
                "cloudCredentials": self.cloud_credentials,
                "profile": self.profile,
                "hashAlgorithm": self.hash_algorithm,
                "sigFieldMeasurementUnit": self.sig_field_measurement_unit,
                "signatureFieldConfig": self.signature_field_config,
                "reason": self.reason,
                "location": self.location,
                "contact": self.contact,
            }
            if self.policy_version:
                data["policyVersion"] = self.policy_version

            # [EN]    Optional parameters — uncomment to use
            # [PT-BR] Parâmetros opcionais — descomente para usar
            # data["signatureFieldName"]     = "SignatureField1"
            # data["signatureTextConfig"]    = '[{"pageNumber":1,"coordinateX":200,"coordinateY":460,"text":"Signed","fontSize":10,"textColor":"BLACK"}]'
            # data["mdpPermissionLevel"]     = "1"
            # data["passwordsForDecryption"] = '["password"]'
            # data["documentInfoMetadata"]   = '{"title":"My Doc"}'
            # data["signatureQrCodeConfig"]  = '[...]'

            _index_field_configs(data)
            resp = requests.post(sign_url, headers=headers, files=files, data=data, timeout=120)
            resp.raise_for_status()

            zip_bytes = self._download_and_zip(resp.json(), [p.name for p in pdf_files], self.authorization)
            Path(output_dir).mkdir(parents=True, exist_ok=True)
            out_path = str(Path(output_dir) / f"signed_pdf_cloud_{int(time.time() * 1000)}.zip")
            with open(out_path, "wb") as out:
                out.write(zip_bytes)

            logger.info("PAdES Cloud signing complete. Output: %s", out_path)
            return out_path

        except requests.HTTPError as e:
            logger.error("SolidSign API error %s: %s", e.response.status_code, e.response.text)
        except Exception as e:
            logger.error("Unexpected error during PAdES Cloud signing: %s", e)
        finally:
            for f in opened:
                f.close()

        return None

    # ─── Form endpoint (all params from caller) ───────────────────────────────

    def sign_with_cloud_form(
        self,
        authorization: str,
        base_url: str,
        cloud_credentials: str,
        documents: List[Tuple[bytes, str]],
        signature_images: List[Tuple[bytes, str]],
        profile: Optional[str] = None,
        hash_algorithm: Optional[str] = None,
        policy_version: Optional[str] = None,
        sig_field_measurement_unit: Optional[str] = None,
        signature_field_config: Optional[str] = None,
        reason: Optional[str] = None,
        location: Optional[str] = None,
        contact: Optional[str] = None,
        signature_field_name: Optional[str] = None,
        signature_text_config: Optional[str] = None,
        mdp_permission_level: Optional[str] = None,
        passwords_for_decryption: Optional[str] = None,
        document_info_metadata: Optional[str] = None,
        signature_qr_code_config: Optional[str] = None,
    ) -> Optional[bytes]:
        """
        [EN]    Signs PDF documents via PAdES cloud HSM with all parameters supplied by the caller.
        [PT-BR] Assina PDFs via PAdES HSM em nuvem com todos os parâmetros fornecidos pelo chamador.
        """
        logger.info("PAdES Cloud form signing for %d PDF(s).", len(documents))
        sign_url = base_url.rstrip("/") + "/solidsign/dsig/pdf/sign-hsm-cloud"
        headers = {"Authorization": authorization}

        files: dict = {}
        for i, (content, name) in enumerate(documents):
            files[f"document[{i}]"] = (name, content, "application/pdf")
        for i, (content, name) in enumerate(signature_images or []):
            files[f"signatureImage[{i}]"] = (name, content, "image/jpeg")

        data: dict = {"cloudCredentials": cloud_credentials}
        if profile:                     data["profile"] = profile
        if hash_algorithm:              data["hashAlgorithm"] = hash_algorithm
        if policy_version:              data["policyVersion"] = policy_version
        if sig_field_measurement_unit:  data["sigFieldMeasurementUnit"] = sig_field_measurement_unit
        if signature_field_config:      data["signatureFieldConfig"] = signature_field_config
        if reason:                      data["reason"] = reason
        if location:                    data["location"] = location
        if contact:                     data["contact"] = contact
        if signature_field_name:        data["signatureFieldName"] = signature_field_name
        if signature_text_config:       data["signatureTextConfig"] = signature_text_config
        if mdp_permission_level:        data["mdpPermissionLevel"] = mdp_permission_level
        if passwords_for_decryption:    data["passwordsForDecryption"] = passwords_for_decryption
        if document_info_metadata:      data["documentInfoMetadata"] = document_info_metadata
        if signature_qr_code_config:    data["signatureQrCodeConfig"] = signature_qr_code_config

        try:
            _index_field_configs(data)
            resp = requests.post(sign_url, headers=headers, files=files, data=data, timeout=120)
            resp.raise_for_status()
            orig_names = [name for _, name in documents]
            return self._download_and_zip(resp.json(), orig_names, authorization)
        except requests.HTTPError as e:
            logger.error("SolidSign API error %s: %s", e.response.status_code, e.response.text)
        except Exception as e:
            logger.error("Unexpected error in PAdES Cloud form signing: %s", e)
        return None

    # ─── Internal helper ──────────────────────────────────────────────────────

    def _download_and_zip(self, sign_response: dict, original_names: List[str], auth: str) -> bytes:
        headers = {"Authorization": auth}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for i, doc in enumerate(sign_response.get("documents", [])):
                links_obj = doc.get("_links") or {}
                download_url = (links_obj.get("self") or {}).get("href")
                if not download_url:
                    # [EN]    Fallback to legacy array format: "links": [{"rel","href"}]
                    # [PT-BR] Fallback para o formato antigo em array: "links": [{"rel","href"}]
                    download_url = next(
                        (lnk["href"] for lnk in doc.get("links", []) if lnk.get("rel") == "self"),
                        None,
                    )
                if not download_url:
                    continue
                r = requests.get(download_url, headers=headers, timeout=120)
                if r.status_code == 200:
                    zf.writestr(f"signed_{original_names[i]}", r.content)
        return buf.getvalue()
