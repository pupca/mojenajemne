/** A synthetic Air Bank notice (real layout, made-up data). Unsigned, so the app must not trust it. */
export function notice(ref: string, amount = '28 000,00') {
  return [
    'Date: Sat, 5 Dec 2026 21:09:02 +0100',
    'To: test@avize.localhost',
    'From: Air Bank<info@airbank.cz>',
    'Subject: =?utf-8?B?' + Buffer.from('Zvýšení zůstatku na účtu Běžný účet').toString('base64') + '?=',
    `Message-ID: <e2e-${ref}@localhost.localdomain>`,
    'MIME-Version: 1.0',
    'Content-Transfer-Encoding: 8bit',
    'Content-Type: text/plain; charset="utf-8"',
    '',
    'Dobrý den,',
    '',
    `zůstatek na účtu Běžný účet číslo 19-2000145399/0800 se zvýšil o částku ${amount} CZK.`,
    '',
    'Příchozí úhrada z účtu Jana Nováková číslo 2000145399/0300',
    `Částka: ${amount} CZK`,
    'Datum zaúčtování: 05.12.2026',
    'Variabilní symbol: 2026002',
    `Kód transakce: ${ref}`,
    '',
  ].join('\r\n')
}
