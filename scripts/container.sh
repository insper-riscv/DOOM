#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
#
# Biblioteca incluída (com `source`) por run.sh e menu_test.sh; não é executada
# sozinha. Define run_in_container, que reexecuta o script chamador dentro do
# container dev_tools, a menos que ele já rode lá (DOOM_IN_CONTAINER=1).
#
# Variáveis: DEV_TOOLS_IMAGE (imagem do container), OPT, OUT, RAM_ORIGIN,
# RAM_LENGTH, TARGET e PLATFORM_DIR (repassadas ao container quando definidas).

readonly DEV_TOOLS_REPO=ghcr.io/insper-riscv/dev_tools
readonly DEV_TOOLS_IMAGE=${DEV_TOOLS_IMAGE:-${DEV_TOOLS_REPO}:latest}

# Variáveis de ambiente repassadas ao container.
readonly PASSED_VARS=(
  WAD_DIR WAD_SET MENU MENU_SCRIPT MENU_STOP DOOM_IN_CONTAINER OPT OUT
  RAM_ORIGIN RAM_LENGTH TARGET PLATFORM_DIR MEASURE MEASURE_STOP MENU_AUTO
  MENU_AUTO_GAME MENU_AUTO_DEMO VIDEO INTERACTIVE HUD SD SDFS ONDEMAND
  TESTKEYS IDLE_MS PROFILE FB_SCRATCH VSYNC VCRC_FRAMES EXPECTED_CRC32 MODE
)

#######################################
# Executa o script no container, com a pasta do projeto montada em /w.
# Não retorna quando o container é lançado, e retorna 0 quando o script já roda
# dentro dele.
# Globais:
#   DEV_TOOLS_IMAGE, DOOM_IN_CONTAINER, WAD_DIR, PASSED_VARS
# Argumentos:
#   Caminho do script a executar e os argumentos dele.
# Saída:
#   Escreve no stderr quando o docker não existe.
#######################################
run_in_container() {
  local script=$1
  shift
  if [[ ${DOOM_IN_CONTAINER:-0} == 1 ]]; then
    return 0
  fi
  if ! command -v docker >/dev/null 2>&1; then
    echo "docker indisponivel: rode no container dev_tools com" \
      "DOOM_IN_CONTAINER=1" >&2
    exit 1
  fi
  # As WADs do usuário (fetch.py --wad-dir) ficam fora da pasta do projeto:
  # monta a pasta delas, só para leitura.
  local wad_dir=${WAD_DIR:-}
  if [[ -z $wad_dir && -f .wad-dir ]]; then
    wad_dir=$(cat .wad-dir)
  fi
  local mounts=()
  if [[ -n $wad_dir && -d $wad_dir ]]; then
    mounts=(-v "$wad_dir:$wad_dir:ro")
    export WAD_DIR=$wad_dir
  fi
  local env_args=()
  local name
  for name in "${PASSED_VARS[@]}"; do
    env_args+=(-e "$name")
  done
  exec docker run --rm --user "$(id -u):$(id -g)" -e HOME=/w/.home \
    "${mounts[@]}" "${env_args[@]}" -e DOOM_IN_CONTAINER=1 \
    -v "$PWD":/w -w /w "$DEV_TOOLS_IMAGE" bash "/w/$script" "$@"
}
