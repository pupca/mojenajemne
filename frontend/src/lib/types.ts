export type MemberRole = 'owner' | 'manager'
export type LeaseRef = { id: number; label: string }
export type BankTransaction = {
  id: number
  source: 'email' | 'upload'
  bank: string
  bank_label: string
  /** The bank's DKIM signature checked out. */
  verified: boolean
  direction: 'in' | 'out'
  amount: number
  currency: string
  booked_on: string
  own_account: string
  counter_account: string
  counter_name: string
  variable_symbol: string
  bank_reference: string
  status: 'proposed' | 'review' | 'matched' | 'ignored'
  status_label: string
  suggested_lease: LeaseRef | null
  reason: string
  lease: LeaseRef | null
  received_at: string
  decided_at: string | null
}
export type Organization = { id: number; name: string; role: MemberRole }
export type Member = {
  id: number
  name: string
  email: string
  role: MemberRole
  role_label: string
  /** 'active' once they have logged in. */
  status: 'active' | 'invited'
  invited_at: string | null
  is_me: boolean
}
export type Me = {
  id: number
  email: string
  name: string
  is_staff: boolean
  /** The user is the contact person of a lease and uses the tenant portal. */
  portal: boolean
  organizations: Organization[]
}

export type PortalStatus = 'none' | 'invited' | 'active'

export type ChargeRuleKind = 'rent' | 'advance' | 'extra_rent'

export type ChargeRule = {
  id: number
  item_key: string
  kind: ChargeRuleKind
  label: string
  property: number | null
  amount: number
  valid_from: string
  valid_to: string | null
  amendment: number | null
}

export type PropertyKind = 'flat' | 'house' | 'garage' | 'parking' | 'commercial' | 'other'

export type LeaseStatus = 'draft' | 'active' | 'ended'

export type TenantRef = { id: number; name: string }

/** A lease as listed under a property or a tenant. */
export type LeaseSummary = {
  id: number
  property: number
  property_name: string
  address: string
  tenants: TenantRef[]
  tenant_names: string
  start_date: string
  end_date: string | null
  status: LeaseStatus
  current?: boolean
}

export type Occupancy = 'occupied' | 'vacant' | 'inactive'

/** The rented thing itself: a flat, garage or parking space at an address. */
export type Property = {
  id: number
  name: string
  address: string
  kind: PropertyKind
  status: 'active' | 'inactive'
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

export type PropertyPhoto = { id: number; url: string; width: number; height: number; position: number }

export type PropertyDetail = Property & { leases: LeaseSummary[]; photos: PropertyPhoto[] }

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
  portal_status: PortalStatus
  portal_invited_at: string | null
}

export type AmendmentChange = {
  id?: number
  kind: 'set_amount' | 'add_item'
  item_key?: string
  charge_kind?: ChargeRuleKind | ''
  label?: string
  property?: number | null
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
  property: number
  property_name: string
  address: string
  tenants: number[]
  tenant_names: string
  tenant_list: TenantRef[]
  contact: number | null
  contact_detail: {
    id: number
    name: string
    email: string
    portal_status: PortalStatus
    portal_invited_at: string | null
  } | null
  start_date: string
  end_date: string | null
  status: LeaseStatus
  due_day: number
  variable_symbol: string
  bank_account: string
  payment_reference: string
  charge_rules: ChargeRule[]
  /** Why the start cannot change or the lease cannot be deleted ("" = allowed); null in lists. */
  locks: { start: string; delete: string } | null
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

export type OverviewItemKind =
  | 'overdue'
  | 'sign_me'
  | 'no_charges'
  | 'due'
  | 'unsigned'
  | 'awaiting_tenant'
  | 'ending'
  | 'starting'
  | 'amendment'
  | 'vacant'

/** One thing to handle on the home screen, computed by the server. */
export type OverviewItem = {
  kind: OverviewItemKind
  property: number
  property_name: string
  address: string
  lease: number | null
  tenants: TenantRef[]
  amount: number | null
  date: string | null
  days: number | null
  label: string
  photo_count?: number
  /** Document items (sign_me, awaiting_tenant, unsigned): the document and its title in `label`. */
  document?: number
  pdf?: boolean
  declined?: boolean
}

export type Overview = {
  month: string
  expected: number
  /** Part of `expected` from lease rules whose charges are not issued yet. */
  planned: number
  received: number
  overdue: number
  overdue_leases: number
  active_leases: number
  properties: number
  occupied: number
  vacant: number
  worklist: OverviewItem[]
  recent_payments: {
    id: number
    received_on: string
    amount: number
    lease: number
    property_name: string
    tenant_names: string
  }[]
}

export type DocumentKind = 'contract' | 'amendment' | 'handover' | 'settlement' | 'other'

export type LeaseDocument = {
  id: number
  kind: DocumentKind
  kind_label: string
  title: string
  amendment: number | null
  amendment_label: string
  original_name: string
  content_type: string
  size: number
  published: boolean
  created_at: string
  url: string
  signature: Signature | null
  signature_history: SignatureHistoryItem[]
  locked: boolean
  uploaded_by_name: string
}

export type SignatureHistoryItem = {
  id: number
  method: Signature['method']
  status: Signature['status']
  status_label: string
  created_at: string
  cancelled_at: string | null
  decline_reason: string
}

export type SignatureSigner = {
  id: number
  role: 'tenant' | 'landlord'
  name: string
  email: string
  status: 'pending' | 'signed' | 'declined'
  notified_at: string | null
  signed_at: string | null
  declined_at: string | null
  decline_reason: string
  verified_by: string
  ip_address: string | null
  user_agent: string
}

export type Signature = {
  id: number
  method: 'in_app' | 'external'
  status: 'pending' | 'completed' | 'declined' | 'cancelled'
  status_label: string
  created_at: string
  created_by: string
  completed_at: string | null
  signed_on: string | null
  note: string
  document_sha256: string
  signed_sha256: string
  /** The signed PDF exists; the document's url then serves only it. */
  signed: boolean
  signers: SignatureSigner[]
}

export type PortalLeaseSummary = {
  id: number
  property_name: string
  address: string
  organization: string
  start_date: string
  end_date: string | null
  status: LeaseStatus
  status_label: string
}

export type PortalLease = PortalLeaseSummary & {
  tenant_name: string
  due_day: number
  bank_account: string
  variable_symbol: string
  monthly: { label: string; kind: string; amount: number }[]
  outstanding: number
  overdue: number
  credit: number
  next_due: { date: string; amount: number } | null
  history: HistoryRow[]
  qr_payment: string | null
  payments: { id: number; received_on: string; amount: number }[]
  documents_to_sign: number
}

export type PortalDocument = {
  id: number
  title: string
  kind_label: string
  created_at: string
  size: number
  content_type: string
  url: string
  signature: {
    method: Signature['method']
    status: Signature['status']
    status_label: string
    completed_at: string | null
    signed_on: string | null
    my_status: SignatureSigner['status'] | null
    signers: {
      name: string
      role: SignatureSigner['role']
      status: SignatureSigner['status']
      signed_at: string | null
    }[]
  } | null
}
