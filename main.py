"""
[EN]    PAdES (PDF) signing example using a cloud HSM certificate (PSC/HSM).
        Start: uvicorn main:app --port 8090 --reload
        Batch: POST http://localhost:8090/api/pdf/sign-cloud
        Form:  POST http://localhost:8090/api/pdf/sign-cloud/form

[PT-BR] Exemplo de assinatura PAdES (PDF) com certificado em nuvem (PSC/HSM).
        Iniciar: uvicorn main:app --port 8090 --reload
        Lote:    POST http://localhost:8090/api/pdf/sign-cloud
        Form:    POST http://localhost:8090/api/pdf/sign-cloud/form
"""

import logging
import os
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import Response

from service import PdfCloudService

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s")

app = FastAPI(title="SolidSign — PDF Cloud Example")
service = PdfCloudService()


@app.post("/api/pdf/sign-cloud")
async def sign_cloud_folder():
    """
    [EN]    Scans the configured input folder for .pdf files and signs them via cloud HSM.
    [PT-BR] Escaneia a pasta de entrada configurada por arquivos .pdf e os assina via HSM em nuvem.
    """
    input_path = os.getenv("SOLIDSIGN_BATCH_INPUT_PATH", "")
    output_path = os.getenv("SOLIDSIGN_BATCH_OUTPUT_PATH", "")

    folder = Path(input_path)
    if not folder.exists() or not folder.is_dir():
        return {"error": f"Invalid input path: {input_path}"}

    pdf_files = list(folder.glob("*.pdf"))
    if not pdf_files:
        return {"message": f"No PDF files found in {input_path}"}

    result_path = service.sign_with_cloud(pdf_files, output_path)
    if result_path:
        return {"message": f"Processing completed! ZIP generated at: {result_path}"}
    return {"error": "Processing failed. Check logs."}


@app.post("/api/pdf/sign-cloud/form")
async def sign_cloud_form(
    document: List[UploadFile] = File(...),
    authorization: str = Form(...),
    baseUrl: str = Form(...),
    cloudCredentials: str = Form(...),
    signatureImage: Optional[List[UploadFile]] = File(default=None),
    profile: Optional[str] = Form(default=None),
    hashAlgorithm: Optional[str] = Form(default=None),
    policyVersion: Optional[str] = Form(default=None),
    sigFieldMeasurementUnit: Optional[str] = Form(default=None),
    signatureFieldConfig: Optional[str] = Form(default=None),
    reason: Optional[str] = Form(default=None),
    location: Optional[str] = Form(default=None),
    contact: Optional[str] = Form(default=None),
    signatureFieldName: Optional[str] = Form(default=None),
    signatureTextConfig: Optional[str] = Form(default=None),
    mdpPermissionLevel: Optional[str] = Form(default=None),
    passwordsForDecryption: Optional[str] = Form(default=None),
    documentInfoMetadata: Optional[str] = Form(default=None),
    signatureQrCodeConfig: Optional[str] = Form(default=None),
):
    """
    [EN]    Form signing endpoint — receives documents and all parameters from the request.
    [PT-BR] Endpoint de formulário — recebe documentos e todos os parâmetros da requisição.
    """
    docs = [(await d.read(), d.filename) for d in document]
    imgs = [(await img.read(), img.filename) for img in (signatureImage or [])]

    zip_bytes = service.sign_with_cloud_form(
        authorization=authorization,
        base_url=baseUrl,
        cloud_credentials=cloudCredentials,
        documents=docs,
        signature_images=imgs,
        profile=profile,
        hash_algorithm=hashAlgorithm,
        policy_version=policyVersion,
        sig_field_measurement_unit=sigFieldMeasurementUnit,
        signature_field_config=signatureFieldConfig,
        reason=reason,
        location=location,
        contact=contact,
        signature_field_name=signatureFieldName,
        signature_text_config=signatureTextConfig,
        mdp_permission_level=mdpPermissionLevel,
        passwords_for_decryption=passwordsForDecryption,
        document_info_metadata=documentInfoMetadata,
        signature_qr_code_config=signatureQrCodeConfig,
    )

    if zip_bytes:
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": "attachment; filename=signed_pdf.zip"},
        )
    return Response(content="Processing failed. Check logs.", status_code=500)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8090)
