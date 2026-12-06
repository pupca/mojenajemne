/* Global setup and teardown of e2e coverage (#128): clear the previous run, merge the workers' data. */
import MCR from 'monocart-coverage-reports'
import { COVERAGE, coverageOptions } from './coverage'

export default async function setup() {
  if (!COVERAGE) return
  MCR(coverageOptions).cleanCache()
  return async () => {
    await MCR(coverageOptions).generate()
  }
}
