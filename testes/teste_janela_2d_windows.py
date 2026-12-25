"""Testes de janela 2D nativa no Windows PE32+ (USER32.dll + GDI32.dll + KERNEL32.dll)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from lusocodigo.empacotadores.executavel_windows import empacotar_pe_executavel, gravar_pe_executavel
from lusocodigo.nucleo.nivel3 import compilar_nivel3
from lusocodigo.nucleo.tabela import TabelaArquitetura


@pytest.mark.binario
def test_pe_janela_2d_importacoes_e_execucao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
função principal devolve inteiro_64:
    ponteiro j = sistema_criar_janela("Teste LusoCódigo 2D", 160, 120, 2)
    se j igual 0:
        devolver 1
    inteiro_64 quadros = 0
    enquanto sistema_janela_ativa(j) e quadros menor_que 2:
        sistema_limpar_janela(j, 6067452)
        sistema_desenhar_retângulo(j, 10, 10, 32, 24, 14688288)
        sistema_mostrar_janela(j)
        se sistema_tecla_premida(27):
            quebrar
        sistema_esperar_milissegundos(10)
        quadros = quadros + 1
    devolver 0
"""
    res_x86 = compilar_nivel3(codigo, tabela_x86_64, alvo_so="windows_pe")
    pe_bytes = empacotar_pe_executavel(res_x86)
    assert b"KERNEL32.dll" in pe_bytes
    assert b"USER32.dll" in pe_bytes
    assert b"GDI32.dll" in pe_bytes
    assert b"CreateWindowExA" in pe_bytes
    assert b"StretchDIBits" in pe_bytes
    assert b"GetAsyncKeyState" in pe_bytes

    if sys.platform == "win32":
        exe_path = gravar_pe_executavel(res_x86, tmp_path / "janela_2d_teste.exe")
        proc = subprocess.run([str(exe_path)], capture_output=True, timeout=10, check=False)
        assert proc.returncode == 0

        # Verifica também o fecho nativo pelo botão X (WM_CLOSE via CloseMainWindow).
        codigo_fecho = """
função principal devolve inteiro_64:
    ponteiro j = sistema_criar_janela("Teste Fecho X", 160, 120, 2)
    se j igual 0:
        devolver 1
    inteiro_64 quadros = 0
    enquanto sistema_janela_ativa(j) e quadros menor_que 300:
        sistema_limpar_janela(j, 0)
        sistema_mostrar_janela(j)
        sistema_esperar_milissegundos(20)
        quadros = quadros + 1
    devolver 0
"""
        res_fecho = compilar_nivel3(codigo_fecho, tabela_x86_64, alvo_so="windows_pe")
        exe_fecho = gravar_pe_executavel(res_fecho, tmp_path / "janela_fecho_x.exe")
        ps = (
            f"$p = Start-Process -FilePath '{exe_fecho}' -PassThru; "
            "Start-Sleep -Milliseconds 400; "
            "$null = $p.CloseMainWindow(); "
            "$p.WaitForExit(4000) | Out-Null; "
            "if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force; exit 2 }; "
            "exit $p.ExitCode"
        )
        proc_fecho = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=15, check=False)
        assert proc_fecho.returncode == 0
