/*
 * Synthetic demo data for the design drafts under /navrhy. Nothing here comes from the API;
 * names, accounts and amounts are invented. Amounts are in haléře like the API.
 */

export type BankTx = {
  id: number
  date: string
  amount: number
  counterparty: string
  account: string
  vs: string
  message: string
  suggestion: { lease: string; tenant: string; confidence: 'high' | 'medium' | 'none'; reason: string } | null
}

export const transactions: BankTx[] = [
  {
    id: 1,
    date: '3. 12. 2026',
    amount: 19_500_00,
    counterparty: 'VESELY ONDREJ',
    account: '2400112233/2010',
    vs: '2026103',
    message: 'najem 12/2026',
    suggestion: {
      lease: 'Byt 1C · Korunní 18',
      tenant: 'Ondřej Veselý',
      confidence: 'high',
      reason: 'Shoda variabilního symbolu 2026103 a částky s předpisem za prosinec.',
    },
  },
  {
    id: 2,
    date: '3. 12. 2026',
    amount: 21_400_00,
    counterparty: 'MALA TEREZA',
    account: '1022334455/0300',
    vs: '',
    message: 'najem listopad + prosinec cast',
    suggestion: {
      lease: 'Byt 3A · Korunní 18',
      tenant: 'Tereza Malá',
      confidence: 'medium',
      reason: 'Účet plátce je u smlouvy uložený, chybí variabilní symbol.',
    },
  },
  {
    id: 3,
    date: '2. 12. 2026',
    amount: 1_800_00,
    counterparty: 'KOLAR MARTIN',
    account: '670100-2201345678/6210',
    vs: '900412',
    message: 'garaz',
    suggestion: null,
  },
  {
    id: 4,
    date: '1. 12. 2026',
    amount: 3_000_00,
    counterparty: 'NOVAKOVA JANA',
    account: '19-5566778899/0800',
    vs: '2026001',
    message: 'zalohy 12',
    suggestion: {
      lease: 'Byt 2B · Pod Dvorem 12',
      tenant: 'Jana Nováková',
      confidence: 'high',
      reason: 'Shoda VS 2026001, částka odpovídá zálohám na služby.',
    },
  },
]

export const openItems = [
  { id: 1, label: 'Nájemné · prosinec 2026', due: '15. 12. 2026', amount: 16_500_00 },
  { id: 2, label: 'Zálohy na služby · prosinec 2026', due: '15. 12. 2026', amount: 3_000_00 },
  { id: 3, label: 'Nájemné · listopad 2026 (zbývá)', due: '15. 11. 2026', amount: 7_500_00 },
]

export const tenant = {
  name: 'Jana Nováková',
  unit: 'Byt 2B',
  address: 'Pod Dvorem 12, 150 00 Praha 5',
  landlord: 'Pilot',
  outstanding: 28_000_00,
  due: '15. 12. 2026',
  account: '19-2000145399/0800',
  vs: '2026001',
  monthly: [
    { label: 'Nájemné', amount: 25_000_00 },
    { label: 'Zálohy na služby', amount: 3_000_00 },
  ],
  change: { from: '1. 1. 2027', label: 'dodatku č. 2', total: 29_500_00, diff: 1_500_00 },
  history: [
    { period: 'listopad 2026', paid: 28_000_00, charged: 28_000_00, status: 'paid' as const },
    { period: 'říjen 2026', paid: 28_000_00, charged: 28_000_00, status: 'paid' as const },
    { period: 'září 2026', paid: 20_000_00, charged: 28_000_00, status: 'partially_paid' as const },
  ],
  documents: [
    { name: 'Nájemní smlouva', date: '20. 12. 2025', size: '412 kB' },
    { name: 'Dodatek č. 1 – zvýšení záloh', date: '1. 6. 2026', size: '96 kB' },
    { name: 'Dodatek č. 2 – inflační doložka', date: '28. 11. 2026', size: '88 kB' },
    { name: 'Vyúčtování služeb 2025', date: '30. 4. 2026', size: '230 kB' },
  ],
}
