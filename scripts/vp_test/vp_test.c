/* vp_test.c -- teste de video (VGA) e teclado (PS/2) da plataforma doom, para
 * rodar da SDRAM.
 *
 * Video: programa a paleta de 256 entradas e desenha, no framebuffer indexado
 * de 320x200 do VIDEO, oito barras de cores, uma rampa de cinza, uma moldura de
 * 1 pixel, um quadrado que se move devagar e quatro caixas de seta que acendem
 * enquanto a tecla correspondente esta pressionada. Teclado: le o KBD por
 * sondagem e imprime pela JTAG UART, para cada evento, a sequencia de bytes do
 * conjunto 2 (make, F0 de break, E0 de estendido), o nome da tecla e se foi
 * pressionada ou solta.
 *
 * Sem libc: so acessos a registradores e a UART. Enderecos da plataforma doom
 * (platform.yaml).
 */
#include <stdbool.h>
#include <stdint.h>

#include "doom_palette.h"

/* Base dos registradores do VIDEO. */
#define VIDEO_BASE 0x80100000u
/* Base dos registradores do KBD. */
#define KBD_BASE 0x80007000u
/* Base dos registradores da JTAG UART. */
#define UART_BASE 0xC0000000u
/* Endereço da parte baixa do contador mtime. */
#define MTIME_LO 0xE000BFF8u

/* Acesso de 32 bits ao registrador no endereço addr. */
#define REG(addr) (*(volatile uint32_t*)(addr))

/* VIDEO: registradores em palavras (video.md, secao 4), paleta a partir da
 * palavra 256, framebuffer em 0x20000. */
#define VID_CONTROL REG(VIDEO_BASE + 0u)
/* Contador de quadros do VIDEO. */
#define VID_FRAMES REG(VIDEO_BASE + 8u)
/* Registrador de geometria do VIDEO. */
#define VID_GEOMETRY REG(VIDEO_BASE + 12u)
/* Registrador de formato do VIDEO. */
#define VID_FORMAT REG(VIDEO_BASE + 16u)
/* Entrada i da paleta do VIDEO. */
#define VID_PALETTE(i) REG(VIDEO_BASE + 0x400u + 4u * (uint32_t)(i))
/* Framebuffer do VIDEO, um byte de índice por pixel. */
#define FB ((volatile uint8_t*)(VIDEO_BASE + 0x20000u))

/* Largura do framebuffer, em pixels. */
#define FB_W 320
#define FB_H 200

/* KBD (ps2_keyboard.md, secao 3). */
#define KBD_DATA REG(KBD_BASE + 0u)
/* Registrador de estado do KBD. */
#define KBD_STATUS REG(KBD_BASE + 4u)
/* Bit do estado: há um byte recebido. */
#define KBD_RX_VALID 0x01u
/* Bit do estado: a fila do KBD estourou. */
#define KBD_RX_OVERFLOW 0x04u
/* Bit do estado: erro de paridade ou de quadro. */
#define KBD_RX_ERROR 0x08u

/* UART JTAG (stdio.c da plataforma): dado em +0, estado em +8 (bits 7:0 lugares
 * livres, bit 17 hospedeiro ouvindo). */
#define UART_TX REG(UART_BASE + 0u)
/* Registrador de estado da JTAG UART. */
#define UART_STATUS REG(UART_BASE + 8u)

/* Indices fixos da paleta. */
enum {
    kCBlack = 0,
    kCWhite,
    kCYellow,
    kCCyan,
    kCGreen,
    kCMagenta,
    kCRed,
    kCBlue,
    kCOrange,
    kCDarkgray,
    kCBoxbg,
    kCUnused11,
    kCUnused12,
    kCBoxlit,
    kCUnused14,
    kCUnused15,
    kCRamp0 = 16
};

/* ---------------------------------------------------------------- UART */

/* Envia um caractere à UART. */
static void UartPutc(char c) {
    uint32_t st = UART_STATUS;
    if (((st >> 17) & 1u) == 0u) {
        return; /* ninguem ouvindo: descarta, como a stdio do runtime */
    }
    for (uint32_t polls = 0; (st & 0xFFu) == 0u; polls++) {
        if (polls == 200000u) {
            return;
        }
        st = UART_STATUS;
    }
    UART_TX = (uint8_t)c;
}

/* Envia uma cadeia de caracteres à UART. */
static void UartPuts(const char* s) {
    while (*s != '\0') {
        UartPutc(*s++);
    }
}

/* Envia um byte à UART em dois dígitos hexadecimais. */
static void UartHex8(uint8_t v) {
    static const char digits[] = "0123456789ABCDEF";
    UartPutc(digits[v >> 4]);
    UartPutc(digits[v & 15u]);
}

/* Envia um inteiro à UART em decimal. */
static void UartDec(uint32_t v) {
    char buf[10];
    int n = 0;
    do {
        buf[n++] = (char)('0' + (v % 10u));
        v /= 10u;
    } while (v != 0u);
    while (n > 0) {
        UartPutc(buf[--n]);
    }
}

/* ---------------------------------------------------------------- video */

/* Pinta o pixel (x, y) com o índice idx. */
static void PutPx(int x, int y, uint8_t idx) { FB[y * FB_W + x] = idx; }

/* Pinta um retângulo com o índice idx. */
static void FillRect(int x0, int y0, int w, int h, uint8_t idx) {
    for (int y = y0; y < y0 + h; y++) {
        for (int x = x0; x < x0 + w; x++) {
            PutPx(x, y, idx);
        }
    }
}

/* Cor com niveis de 0 a 15 por canal, na largura de canal da placa (RGB444 na
 * DE0-CV, RGB888 na DE2-115). */
static uint32_t Rgb(uint32_t r, uint32_t g, uint32_t b) {
    return DoomPaletteWord(r * 17u, g * 17u, b * 17u,
                           DoomPaletteChannelBits(VID_FORMAT));
}

/* Escreve a paleta de teste no VIDEO. */
static void PaletteInit(void) {
    VID_PALETTE(kCBlack) = Rgb(0, 0, 0);
    VID_PALETTE(kCWhite) = Rgb(15, 15, 15);
    VID_PALETTE(kCYellow) = Rgb(15, 15, 0);
    VID_PALETTE(kCCyan) = Rgb(0, 15, 15);
    VID_PALETTE(kCGreen) = Rgb(0, 15, 0);
    VID_PALETTE(kCMagenta) = Rgb(15, 0, 15);
    VID_PALETTE(kCRed) = Rgb(15, 0, 0);
    VID_PALETTE(kCBlue) = Rgb(0, 0, 15);
    VID_PALETTE(kCOrange) = Rgb(15, 8, 0);
    VID_PALETTE(kCDarkgray) = Rgb(4, 4, 4);
    VID_PALETTE(kCBoxbg) = Rgb(0, 0, 5);
    VID_PALETTE(kCBoxlit) = Rgb(0, 5, 0);
    VID_PALETTE(kCUnused11) = Rgb(15, 15, 15);
    VID_PALETTE(kCUnused12) = Rgb(15, 15, 15);
    VID_PALETTE(kCUnused14) = Rgb(15, 15, 15);
    VID_PALETTE(kCUnused15) = Rgb(15, 15, 15);
    /* As 240 entradas restantes formam a rampa: o nivel de cinza (0 a 15)
     * cresce com o indice. */
    for (uint32_t k = 0; k < 240u; k++) {
        uint32_t level = k / 15u;
        VID_PALETTE(kCRamp0 + k) = Rgb(level, level, level);
    }
}

/* Layout em linhas do framebuffer. */
#define BARS_Y 1
#define BARS_H 79
/* Linha da rampa de cinzas. */
#define RAMP_Y 80
#define RAMP_H 20
/* Linha da faixa de cores. */
#define LANE_Y 100
#define LANE_H 32
/* Lado dos quadrados de teste. */
#define SQ_SIZE 16
/* Linha dos quadrados de teste. */
#define SQ_Y 108
/* Linha das caixas das setas. */
#define BOX_Y 136
/* Largura das caixas das setas. */
#define BOX_W 64
#define BOX_H 48
/* Linha da barra de batimento. */
#define HB_Y 190

/* Desenha as partes fixas da tela de teste. */
static void DrawStatic(void) {
    static const uint8_t bars[8] = {kCWhite,   kCYellow, kCCyan, kCGreen,
                                    kCMagenta, kCRed,    kCBlue, kCBlack};

    FillRect(0, 0, FB_W, FB_H, kCBlack);
    for (int i = 0; i < 8; i++) {
        FillRect(i * 40, BARS_Y, 40, BARS_H, bars[i]);
    }
    /* Rampa: 320 colunas sobre as 240 entradas da rampa, 20 colunas por nivel
     * visivel. */
    for (int x = 0; x < FB_W; x++) {
        for (int y = RAMP_Y; y < RAMP_Y + RAMP_H; y++) {
            PutPx(x, y, (uint8_t)(kCRamp0 + (x * 3) / 4));
        }
    }
    /* Moldura de 1 pixel na borda de 320x200. */
    for (int x = 0; x < FB_W; x++) {
        PutPx(x, 0, kCWhite);
        PutPx(x, FB_H - 1, kCWhite);
    }
    for (int y = 0; y < FB_H; y++) {
        PutPx(0, y, kCWhite);
        PutPx(FB_W - 1, y, kCWhite);
    }
}

/* Setas: 0 esquerda, 1 baixo, 2 cima, 3 direita (a ordem do teclado). */
enum { kArrowLeft = 0, kArrowDown, kArrowUp, kArrowRight };

/* Valor absoluto de um inteiro. */
static int Iabs(int v) { return v < 0 ? -v : v; }

/* Diz se o pixel (u, v) da caixa faz parte do desenho da seta. */
static bool ArrowPixel(int dir, int u, int v) {
    int p;
    int c;
    int length;
    int center;

    if (dir == kArrowUp || dir == kArrowDown) {
        p = (dir == kArrowUp) ? v : (BOX_H - 1 - v);
        c = u;
        length = BOX_H;
        center = BOX_W / 2;
    } else {
        p = (dir == kArrowLeft) ? u : (BOX_W - 1 - u);
        c = v;
        length = BOX_W;
        center = BOX_H / 2;
    }
    if (p >= 3 && p <= 27) {
        return Iabs(c - center) <= p - 3;
    }
    if (p >= 28 && p < length - 4) {
        return Iabs(c - center) <= 8;
    }
    return false;
}

/* Coluna da caixa da seta dir. */
static int BoxX(int dir) { return 20 + dir * 76; }

/* Desenha a caixa da seta dir, acesa ou apagada. */
static void DrawArrowBox(int dir, bool lit) {
    uint8_t bg = lit ? kCBoxlit : kCBoxbg;
    uint8_t fg = lit ? kCGreen : kCDarkgray;
    int x0 = BoxX(dir);

    for (int v = 0; v < BOX_H; v++) {
        for (int u = 0; u < BOX_W; u++) {
            PutPx(x0 + u, BOX_Y + v, ArrowPixel(dir, u, v) ? fg : bg);
        }
    }
}

/* Desenha um quadrado na coluna x com o índice idx. */
static void DrawSquare(int x, uint8_t idx) {
    FillRect(x, SQ_Y, SQ_SIZE, SQ_SIZE, idx);
}

/* ---------------------------------------------------------------- teclado */

struct KeyName {
    uint8_t code;
    const char* name;
};

/* Conjunto 2 sem prefixo. */
static const struct KeyName kKeys[] = {{0x01, "F9"},
                                       {0x03, "F5"},
                                       {0x04, "F3"},
                                       {0x05, "F1"},
                                       {0x06, "F2"},
                                       {0x07, "F12"},
                                       {0x09, "F10"},
                                       {0x0A, "F8"},
                                       {0x0B, "F6"},
                                       {0x0C, "F4"},
                                       {0x0D, "TAB"},
                                       {0x0E, "` (acento grave)"},
                                       {0x11, "ALT esquerdo"},
                                       {0x12, "SHIFT esquerdo"},
                                       {0x14, "CTRL esquerdo"},
                                       {0x15, "Q"},
                                       {0x16, "1"},
                                       {0x1A, "Z"},
                                       {0x1B, "S"},
                                       {0x1C, "A"},
                                       {0x1D, "W"},
                                       {0x1E, "2"},
                                       {0x21, "C"},
                                       {0x22, "X"},
                                       {0x23, "D"},
                                       {0x24, "E"},
                                       {0x25, "4"},
                                       {0x26, "3"},
                                       {0x29, "ESPACO"},
                                       {0x2A, "V"},
                                       {0x2B, "F"},
                                       {0x2C, "T"},
                                       {0x2D, "R"},
                                       {0x2E, "5"},
                                       {0x31, "N"},
                                       {0x32, "B"},
                                       {0x33, "H"},
                                       {0x34, "G"},
                                       {0x35, "Y"},
                                       {0x36, "6"},
                                       {0x3A, "M"},
                                       {0x3B, "J"},
                                       {0x3C, "U"},
                                       {0x3D, "7"},
                                       {0x3E, "8"},
                                       {0x41, ", (virgula)"},
                                       {0x42, "K"},
                                       {0x43, "I"},
                                       {0x44, "O"},
                                       {0x45, "0"},
                                       {0x46, "9"},
                                       {0x49, ". (ponto)"},
                                       {0x4A, "/ (barra)"},
                                       {0x4B, "L"},
                                       {0x4C, "; (ponto e virgula)"},
                                       {0x4D, "P"},
                                       {0x4E, "- (hifen)"},
                                       {0x52, "' (apostrofo)"},
                                       {0x54, "[ (colchete)"},
                                       {0x55, "= (igual)"},
                                       {0x58, "CAPS LOCK"},
                                       {0x59, "SHIFT direito"},
                                       {0x5A, "ENTER"},
                                       {0x5B, "] (colchete)"},
                                       {0x5D, "\\ (contrabarra)"},
                                       {0x66, "BACKSPACE"},
                                       {0x69, "KP 1"},
                                       {0x6B, "KP 4"},
                                       {0x6C, "KP 7"},
                                       {0x70, "KP 0"},
                                       {0x71, "KP ."},
                                       {0x72, "KP 2"},
                                       {0x73, "KP 5"},
                                       {0x74, "KP 6"},
                                       {0x75, "KP 8"},
                                       {0x76, "ESC"},
                                       {0x77, "NUM LOCK"},
                                       {0x78, "F11"},
                                       {0x79, "KP +"},
                                       {0x7A, "KP 3"},
                                       {0x7B, "KP -"},
                                       {0x7C, "KP *"},
                                       {0x7D, "KP 9"},
                                       {0x7E, "SCROLL LOCK"},
                                       {0x83, "F7"},
                                       {0x00, nullptr}};

/* Conjunto 2 com o prefixo E0. */
static const struct KeyName kKeysE0[] = {
    {0x11, "ALT direito (AltGr)"},
    {0x12, "(SHIFT falso do PrtSc/Insert)"},
    {0x14, "CTRL direito"},
    {0x1F, "WIN esquerdo"},
    {0x27, "WIN direito"},
    {0x2F, "MENU"},
    {0x4A, "KP /"},
    {0x5A, "KP ENTER"},
    {0x69, "END"},
    {0x6B, "SETA ESQUERDA"},
    {0x6C, "HOME"},
    {0x70, "INSERT"},
    {0x71, "DELETE"},
    {0x72, "SETA BAIXO"},
    {0x74, "SETA DIREITA"},
    {0x75, "SETA CIMA"},
    {0x7A, "PAGE DOWN"},
    {0x7C, "PRINT SCREEN"},
    {0x7D, "PAGE UP"},
    {0x00, nullptr}};

/* Nome da tecla de code na tabela, ou nulo se não houver. */
static const char* Lookup(const struct KeyName* table, uint8_t code) {
    for (; table->name != nullptr; table++) {
        if (table->code == code) {
            return table->name;
        }
    }
    return "(tecla desconhecida)";
}

/* Estado do decodificador de scancodes. */
struct KbdState {
    bool ext;       /* prefixo E0 visto */
    bool brk;       /* prefixo F0 visto */
    int pause_left; /* bytes ainda esperados da sequencia E1 (Pause/Break) */
    uint8_t seq[8]; /* bytes do evento em curso, para imprimir */
    int seq_len;
    uint32_t events;
    uint32_t bytes;
    uint32_t overflows;
    uint32_t errors;
};

/* Estado das setas e de seus prefixos. */
static struct KbdState kbd;

/* Atualiza as caixas das setas com a tecla code. */
static void ArrowUpdate(const struct KbdState* k, uint8_t code, bool pressed) {
    if (!k->ext) {
        return;
    }
    if (code == 0x6B) {
        DrawArrowBox(kArrowLeft, pressed);
    } else if (code == 0x72) {
        DrawArrowBox(kArrowDown, pressed);
    } else if (code == 0x75) {
        DrawArrowBox(kArrowUp, pressed);
    } else if (code == 0x74) {
        DrawArrowBox(kArrowRight, pressed);
    }
}

/* Imprime na UART o evento de tecla name. */
static void ReportEvent(const char* name, bool pressed) {
    UartPuts("KEY ");
    for (int i = 0; i < kbd.seq_len; i++) {
        UartHex8(kbd.seq[i]);
        UartPutc(' ');
    }
    UartPuts("| ");
    UartPuts(name);
    UartPuts(pressed ? " | PRESSIONADA" : " | SOLTA");
    UartPuts("\r\n");
}

/* Decodifica um byte de scancode e atualiza o estado. */
static void KbdByte(uint8_t b) {
    kbd.bytes++;
    if (kbd.seq_len < 8) {
        kbd.seq[kbd.seq_len++] = b;
    }

    if (kbd.pause_left > 0) {
        kbd.pause_left--;
        if (kbd.pause_left == 0) {
            kbd.events++;
            ReportEvent("PAUSE/BREAK", true);
            kbd.seq_len = 0;
        }
        return;
    }
    switch (b) {
        case 0xE0:
            kbd.ext = true;
            return;
        case 0xE1:
            kbd.pause_left = 7;
            return;
        case 0xF0:
            kbd.brk = true;
            return;
        case 0xFA:
        case 0xAA:
        case 0xFE:
        case 0x00:
        case 0xFF:
            if (!kbd.ext && !kbd.brk) {
                UartPuts("CTRL ");
                UartHex8(b);
                UartPuts(b == 0xFA   ? " | ACK\r\n"
                         : b == 0xAA ? " | BAT ok (autoteste)\r\n"
                                     : " | resposta/erro do teclado\r\n");
                kbd.seq_len = 0;
                return;
            }
            break;
        default:
            break;
    }
    /* byte de tecla: completa o evento */
    bool pressed = !kbd.brk;
    const char* name = Lookup(kbd.ext ? kKeysE0 : kKeys, b);
    kbd.events++;
    ReportEvent(name, pressed);
    ArrowUpdate(&kbd, b, pressed);
    kbd.ext = false;
    kbd.brk = false;
    kbd.seq_len = 0;
}

/* Lê do KBD os bytes pendentes e os decodifica. */
static void KbdPoll(void) {
    uint32_t st = KBD_STATUS;

    if ((st & KBD_RX_OVERFLOW) != 0u) {
        kbd.overflows++;
        KBD_STATUS = KBD_RX_OVERFLOW;
        UartPuts("AVISO: fila do teclado estourou (byte perdido)\r\n");
    }
    if ((st & KBD_RX_ERROR) != 0u) {
        kbd.errors++;
        KBD_STATUS = KBD_RX_ERROR;
        UartPuts("AVISO: erro de quadro ou paridade no PS/2\r\n");
    }
    while ((KBD_STATUS & KBD_RX_VALID) != 0u) {
        KbdByte((uint8_t)(KBD_DATA & 0xFFu));
    }
}

/* ---------------------------------------------------------------- principal */

/* Imprime o cabeçalho do teste na UART. */
static void Banner(void) {
    uint32_t geometry = VID_GEOMETRY;
    uint32_t format = VID_FORMAT;

    UartPuts(
        "\r\n[partida] === TESTE VIDEO+PS2 (doom) === VIDEO 0x80100000 KBD "
        "0x80007000 | digite teclas; setas acendem na tela\r\n");
    UartPuts("VIDEO geometria=");
    UartDec(geometry & 0xFFFFu);
    UartPutc('x');
    UartDec(geometry >> 16);
    UartPuts(" bpp=");
    UartDec(format & 0xFFu);
    UartPuts(" escala=");
    UartDec((format >> 8) & 0xFFu);
    UartPuts(" bits/canal=");
    UartDec((format >> 16) & 0xFFu);
    UartPuts((format >> 24) & 1u ? " indexado\r\n" : " direto\r\n");
}

/* Roda o teste de vídeo e de teclado em laço. */
int main(void) {
    Banner();
    PaletteInit();
    DrawStatic();
    for (int d = 0; d < 4; d++) {
        DrawArrowBox(d, false);
    }
    VID_CONTROL = 1u; /* liga a exibicao */
    UartPuts("[video ligado] paleta e desenho prontos\r\n");

    int sq_x = 2;
    int sq_dir = 1;
    DrawSquare(sq_x, kCOrange);
    uint32_t last_frame = VID_FRAMES;
    uint32_t frame_div = 0;
    uint32_t t_last = REG(MTIME_LO);
    uint32_t seconds = 0;
    bool hb = false;

    for (;;) {
        KbdPoll();

        uint32_t frame = VID_FRAMES;
        if (frame != last_frame) {
            last_frame = frame;
            frame_div++;
            if ((frame_div & 1u) ==
                0u) { /* um passo a cada 2 quadros: 30 pixels por segundo */
                DrawSquare(sq_x, kCBlack);
                sq_x += sq_dir;
                if (sq_x + SQ_SIZE >= FB_W - 2 || sq_x <= 2) {
                    sq_dir = -sq_dir;
                }
                DrawSquare(sq_x, kCOrange);
            }
        }

        uint32_t now = REG(MTIME_LO);
        if (now - t_last >= 1000000u) { /* 1 MHz: um segundo */
            t_last += 1000000u;
            seconds++;
            hb = !hb;
            FillRect(150, HB_Y, 20, 6, hb ? kCGreen : kCBlack);
            if ((seconds & 1u) == 0u) {
                UartPuts("HB t=");
                UartDec(seconds);
                UartPuts("s quadros=");
                UartDec(frame);
                UartPuts(" eventos=");
                UartDec(kbd.events);
                UartPuts(" bytes=");
                UartDec(kbd.bytes);
                UartPuts(" overflow=");
                UartDec(kbd.overflows);
                UartPuts(" erros=");
                UartDec(kbd.errors);
                UartPuts("\r\n");
            }
            if ((seconds % 10u) == 0u) {
                Banner();
            }
        }
    }
}
