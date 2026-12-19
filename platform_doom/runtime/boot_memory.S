/* boot_memory.S da plataforma doom: o carregador fixo gravado na BOOT_MEMORY. Todo o comportamento mora no
 * boot_core.S comum (Platform/src/boot); este arquivo só inclui os cabeçalhos que o riscv-tools generate-memory-map escreve
 * a partir do platform.yaml e o núcleo do carregador, que por sua vez inclui os fragmentos de boot das extensões
 * ligadas no núcleo (Platform/Core/src/<Extensão>/boot.inc). */

#include "memory_map.h"
#include "boot_config.h"

#include "../../../../Platform/src/boot/boot_core.S"
