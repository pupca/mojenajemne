export type Organization = { id: number; name: string; role: string }
export type Me = { id: number; email: string; name: string; organizations: Organization[] }

export type ChargeRuleKind = 'rent' | 'advance' | 'unit_rent'

export type ChargeRule = {
  id: number
  item_key: string
  kind: ChargeRuleKind
  label: string
  unit: number | null
  amount: number
  valid_from: string
  valid_to: string | null
  amendment: number | null
}

export type Property = {
  id: number
  name: string
  address: string
  unit_count: number
  occupied_count: number
  vacant_count: number
}

export type UnitKind = 'flat' | 'garage' | 'parking' | 'commercial' | 'other'

export type LeaseStatus = 'draft' | 'active' | 'ended'

export type TenantRef = { id: number; name: string }

/** A lease as listed under a unit or a tenant. */
export type LeaseSummary = {
  id: number
  unit: number
  unit_label: string
  property_name: string
  tenants: TenantRef[]
  tenant_names: string
  start_date: string
  end_date: string | null
  status: LeaseStatus
  current?: boolean
}

export type Occupancy = 'occupied' | 'vacant' | 'inactive'

export type Unit = {
  id: number
  property: number
  property_name: string
  address: string
  label: string
  kind: UnitKind
  status: 'available' | 'rented' | 'inactive'
  occupancy: Occupancy
  current_lease: LeaseSummary | null
  /** Decimal as a string, e.g. "54.0". */
  area: string | null
  layout: string
  floor: number | null
  asking_rent: number | null
  asking_services: number | null
  available_from: string | null
  description: string
  photo_count: number
  cover_photo: string | null
}

export type UnitPhoto = { id: number; url: string; width: number; height: number; position: number }

export type UnitDetail = Unit & { leases: LeaseSummary[]; photos: UnitPhoto[] }

export type Listing = { title: string; text: string; photo_count: number }

export type Tenant = {
  id: number
  name: string
  email: string
  phone: string
  note: string
  leases: LeaseSummary[]
  outstanding: number
  overdue: number
}

export type AmendmentChange = {
  id?: number
  kind: 'set_amount' | 'add_item'
  item_key?: string
  charge_kind?: ChargeRuleKind | ''
  label?: string
  unit?: number | null
  amount: number
  valid_to?: string | null
}

export type Amendment = {
  id: number
  label: string
  signed_on: string | null
  effective_from: string
  status: 'draft' | 'confirmed'
  confirmed_at: string | null
  changes: AmendmentChange[]
}

export type AmendmentPreview = {
  effective_from: string
  changes: {
    item_key: string
    label: string
    old_amount: number | null
    new_amount: number
    valid_from: string
    valid_to: string | null
  }[]
  monthly_total_before: number
  monthly_total_after: number
  affected_issued_charges: { id: number; label: string; period: string; amount: number }[]
  warnings: string[]
}

export type Lease = {
  id: number
  unit: number
  unit_label: string
  property_name: string
  address: string
  tenants: number[]
  tenant_names: string
  tenant_list: TenantRef[]
  start_date: string
  end_date: string | null
  status: LeaseStatus
  due_day: number
  variable_symbol: string
  bank_account: string
  payment_reference: string
  charge_rules: ChargeRule[]
}

export type MonthStatus = 'paid' | 'partially_paid' | 'partially_paid_overdue' | 'overdue' | 'due'

export type HistoryRow = {
  period: string
  due_date: string
  charged: number
  paid: number
  remaining: number
  status: MonthStatus
  items: { id: number; kind: string; label: string; amount: number }[]
}

export type Payment = {
  id: number
  received_on: string
  amount: number
  variable_symbol: string
  note: string
  cancelled_at: string | null
  cancel_reason: string
}

export type Deposit = {
  id: number
  amount: number
  received_on: string | null
  returned_on: string | null
  status: 'pending' | 'received' | 'returned'
}

export type Balance = {
  charged: number
  paid: number
  balance: number
  outstanding: number
  credit: number
  overdue: number
  next_due: { date: string; amount: number } | null
  history: HistoryRow[]
  payments: Payment[]
  deposits: Deposit[]
  qr_payment: string | null
}
