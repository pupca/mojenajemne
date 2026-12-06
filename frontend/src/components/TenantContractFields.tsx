import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { Field, SelectField } from './app-ui'
import type { IdKind } from '../lib/types'
import type { ContractDetails } from '../lib/tenantDetails'

export function TenantContractFields({
  idPrefix,
  value,
  onChange,
  error,
}: {
  idPrefix: string
  value: ContractDetails
  onChange: (patch: Partial<ContractDetails>) => void
  error: (field: keyof ContractDetails) => string | undefined
}) {
  const numberLabel =
    value.id_kind === 'birth_number' ? 'Rodné číslo' : value.id_kind === 'passport' ? 'Číslo pasu' : 'Číslo dokladu'
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <SelectField
        label="Doklad totožnosti"
        id={`${idPrefix}-id-kind`}
        value={value.id_kind}
        onChange={(e) => onChange({ id_kind: e.target.value as IdKind })}
        error={error('id_kind')}
      >
        <option value="">Nevyplněno</option>
        <option value="birth_number">Rodné číslo (občan ČR)</option>
        <option value="passport">Pas (cizinec)</option>
      </SelectField>
      <Field
        label={numberLabel}
        id={`${idPrefix}-id-number`}
        autoComplete="off"
        inputMode={value.id_kind === 'birth_number' ? 'numeric' : undefined}
        placeholder={value.id_kind === 'birth_number' ? '123456/7890' : undefined}
        value={value.id_number}
        onChange={(e) => onChange({ id_number: e.target.value })}
        error={error('id_number')}
      />
      <Field
        label="Datum narození"
        id={`${idPrefix}-birth-date`}
        type="date"
        value={value.birth_date}
        onChange={(e) => onChange({ birth_date: e.target.value })}
        error={error('birth_date')}
      />
      <div className="flex min-h-11 items-center gap-2 sm:mt-6">
        <Checkbox
          id={`${idPrefix}-vat-payer`}
          checked={value.vat_payer}
          onCheckedChange={(checked) => onChange({ vat_payer: checked === true })}
        />
        <Label htmlFor={`${idPrefix}-vat-payer`} className="text-base font-normal">
          Plátce DPH
        </Label>
      </div>
      <Field
        label="Trvalé bydliště"
        id={`${idPrefix}-permanent-address`}
        autoComplete="off"
        value={value.permanent_address}
        onChange={(e) => onChange({ permanent_address: e.target.value })}
        error={error('permanent_address')}
      />
      <Field
        label="Adresa pro doručování (když je jiná)"
        id={`${idPrefix}-delivery-address`}
        autoComplete="off"
        value={value.delivery_address}
        onChange={(e) => onChange({ delivery_address: e.target.value })}
        error={error('delivery_address')}
      />
    </div>
  )
}
