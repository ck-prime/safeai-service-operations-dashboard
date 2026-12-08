import { expect, test } from '@playwright/test'

test('loads real KPIs, updates filters and chart values, and displays calendar gaps', async ({ page }) => {
  const requests: string[] = []
  page.on('request', request => requests.push(request.url()))
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Usage and health overview' })).toBeVisible()
  await expect(page.getByText('44,133,921', { exact: true })).toBeVisible()
  await expect(page.getByText('$16,616.27', { exact: true })).toBeVisible()
  await page.getByRole('combobox', { name: 'Service', exact: true }).selectOption('web-gateway')
  await page.getByRole('combobox', { name: 'Region', exact: true }).selectOption('ap-south-1')
  await page.getByRole('button', { name: /^Date range/ }).click()
  const calendar = page.getByRole('dialog', { name: 'Select date range' })
  await calendar.getByRole('button', { name: 'Oct 18, 2026' }).click()
  await calendar.getByRole('button', { name: 'Oct 20, 2026' }).click()
  await expect(page.getByText('44,133,921', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Apply Filter' }).click()
  await expect(page.getByText('1 unavailable · 0 partial days')).toBeVisible()
  await page.getByRole('combobox', { name: 'Chart metric' }).selectOption('error_rate')
  await expect(page.getByRole('group', { name: /Error rate by date/ })).toBeVisible()
  await expect(page.locator('#services tbody tr')).toHaveCount(1)
  await expect.poll(() => requests.some(url => url.includes('/timeseries?')
    && url.includes('service=web-gateway') && url.includes('metric=error_rate'))).toBeTruthy()
  await page.getByRole('combobox', { name: 'Region', exact: true }).selectOption('eu-west-1')
  await page.getByRole('button', { name: 'Apply Filter' }).click()
  await expect(page.getByText('No observations', { exact: true })).toBeVisible()
  await expect(page.getByText('No services match these filters')).toBeVisible()
  await page.getByRole('button', { name: 'Reset', exact: true }).click()
  await expect(page.getByText('44,133,921', { exact: true })).toBeVisible()
})

test('sorts and paginates service results and opens accessible service details', async ({ page }) => {
  await page.goto('/')
  const table = page.locator('#services')
  await expect(table.locator('tbody tr')).toHaveCount(6)
  await table.getByRole('button', { name: 'Next page' }).click()
  await expect(table.locator('tbody tr')).toHaveCount(2)
  await table.getByRole('button', { name: 'Service', exact: true }).click()
  await expect(table.locator('tbody tr').first()).toContainText('auth-api')
  await table.getByRole('button', { name: 'auth-api', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'auth-api' })
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: 'Daily p95' }).click()
  await expect(dialog.getByText('1 unavailable · 0 partial days')).toBeVisible()
  await expect(dialog.getByText('Missing value · p95_ms')).toBeVisible()
  await dialog.getByRole('button', { name: 'Show daily records' }).click()
  await expect(dialog.getByRole('columnheader', { name: 'Quality flags' })).toBeVisible()
  await expect(dialog.getByText('1–7 of 30')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(table.getByRole('button', { name: 'auth-api', exact: true })).toBeFocused()
})

test('preserves sort and resets pagination when scope changes', async ({ page }) => {
  await page.goto('/')
  const table = page.locator('#services')
  await table.getByRole('button', { name: 'Service', exact: true }).click()
  await table.getByRole('button', { name: 'Next page' }).click()
  await expect(table.getByText('7–8 of 8')).toBeVisible()
  await page.getByRole('combobox', { name: 'Region', exact: true }).selectOption('ap-south-1')
  await page.getByRole('button', { name: 'Apply Filter' }).click()
  await expect(table.getByText('1–5 of 5')).toBeVisible()
  await expect(table.getByRole('columnheader', { name: 'Service', exact: true })).toHaveAttribute('aria-sort', 'ascending')
  await expect(table.locator('tbody tr').first()).toContainText('auth-api')
  await expect(table.locator('tbody tr')).not.toContainText(['reports'])
})

test('reports refresh failures while retaining the last successful values', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('44,133,921', { exact: true })).toBeVisible()
  await page.route('**/api/v1/overview?*', route => route.fulfill({ status: 503 }))
  await page.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Previously loaded data may be out of date')
  await expect(page.getByText('44,133,921', { exact: true })).toBeVisible()
  await page.unroute('**/api/v1/overview?*')
  await page.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Dashboard refreshed' })).toBeAttached()
})

test('fetches a previously visited scope after refresh', async ({ page }) => {
  await page.goto('/')
  const service = page.getByRole('combobox', { name: 'Service', exact: true })
  await service.selectOption('search')
  await page.getByRole('button', { name: 'Apply Filter' }).click()
  await expect(page.locator('#services tbody tr')).toHaveCount(1)
  await page.getByRole('button', { name: 'Reset', exact: true }).click()
  await expect(page.getByText('44,133,921', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Dashboard refreshed' })).toBeAttached()
  const refreshedScope = page.waitForResponse(response => {
    const url = new URL(response.url())
    return url.pathname.endsWith('/overview') && url.searchParams.get('service') === 'search'
  })
  await service.selectOption('search')
  await page.getByRole('button', { name: 'Apply Filter' }).click()
  expect((await refreshedScope).ok()).toBe(true)
})

test('keeps large exact values and reports incomplete coverage', async ({ page }) => {
  await page.route('**/api/v1/overview?*', async route => {
    const response = await route.fetch()
    const payload = await response.json()
    payload.metrics.total_requests = '18014398509481983'
    payload.metrics.total_cost_usd = '1000000000000000000000000.01'
    await route.fulfill({ response, json: payload })
  })
  await page.goto('/')
  await expect(page.getByText('18,014,398,509,481,983', { exact: true })).toBeVisible()
  await expect(page.getByText('$1,000,000,000,000,000,000,000,000.01', { exact: true })).toBeVisible()
  await expect(page.getByText('Coverage 238 of 240 service-region days')).toBeVisible()
  await expect(page.getByText('Coverage 237 of 240 service-region days')).toBeVisible()
})

test('shows loading and API failure, then retries against the real API', async ({ page }) => {
  let release = () => {}
  const gate = new Promise<void>(resolve => { release = resolve })
  let blocked = false
  await page.route('**/api/v1/overview?*', async route => {
    if (blocked) return route.continue()
    await gate
    blocked = true
    await route.fulfill({ status: 500, json: { error: { code: 'test_error', message: 'Test API outage.' } } })
  })
  await page.goto('/')
  await expect(page.getByRole('status').filter({ hasText: 'Loading data' }).first()).toBeVisible()
  release()
  await expect(page.getByRole('alert').filter({ hasText: 'Test API outage.' })).toBeVisible()
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByText('44,133,921', { exact: true })).toBeVisible()
})

test('keeps navigation and filters usable on mobile and exposes quality source rows', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('link', { name: 'Data quality' }).click()
  const quality = page.locator('#quality')
  await quality.getByRole('combobox', { name: 'Finding category' }).selectOption('conflicting_duplicate')
  await quality.locator('.finding summary').filter({ hasText: 'Conflicting duplicate' }).first().click()
  await expect(quality.getByText('All copies quarantined.', { exact: false })).toBeVisible()
  await quality.getByText('Inspect source rows', { exact: false }).click()
  await expect(quality.locator('pre')).toContainText('Payments-API')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})

test('persists dark mode and aligns neighboring widgets', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' })
  await page.goto('/')
  await expect(page.getByText('44,133,921', { exact: true })).toBeVisible()
  const toggle = page.getByRole('button', { name: 'Dark mode' })
  await toggle.click()
  await expect(toggle).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('html')).toHaveCSS('color-scheme', 'dark')
  await expect(page.locator('.panel').first()).toHaveCSS('background-color', 'rgb(20, 32, 51)')
  await page.reload()
  await expect(toggle).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByText('44,133,921', { exact: true })).toBeVisible()
  const heights = await page.locator('.analysis-grid > .panel').evaluateAll(panels =>
    panels.map(panel => panel.getBoundingClientRect().height))
  expect(heights[0]).toBe(heights[1])
  expect(await page.locator('.kpi').evaluateAll(cards => new Set(cards.map(card => card.getBoundingClientRect().height)).size)).toBe(1)
})

test('shows shaped skeletons for a delayed filter and accepts keyboard range selection', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('44,133,921', { exact: true })).toBeVisible()
  let release!: () => void
  const wait = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/v1/*?*', async route => {
    if (new URL(route.request().url()).searchParams.get('start_date') === '2026-10-03') await wait
    await route.continue()
  })
  await page.getByRole('button', { name: /^Date range/ }).click()
  const calendar = page.getByRole('dialog', { name: 'Select date range' })
  await expect(calendar.getByRole('button', { name: 'Oct 1, 2026' })).toBeFocused()
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('ArrowRight')
  await expect(calendar.getByRole('button', { name: 'Oct 3, 2026' })).toBeFocused()
  await page.keyboard.press('Enter')
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('Enter')
  await expect(calendar).not.toBeVisible()
  await page.getByRole('button', { name: 'Apply Filter' }).click()
  await expect(page.locator('.kpi-placeholder')).toHaveCount(4)
  for (const shape of ['chart', 'alerts', 'table', 'quality']) {
    await expect(page.locator(`.skeleton-${shape}`)).toBeVisible()
  }
  release()
  await expect(page.locator('.loading-skeleton')).toHaveCount(0)
  await expect(page.locator('.toolbar-date')).toHaveText('Oct 3 – Oct 4, 2026')
})
