import {
  BadgeDollarSign,
  BarChart3,
  Bot,
  Boxes,
  ClipboardCheck,
  FileText,
  LayoutDashboard,
  LineChart,
  Map,
  Megaphone,
  Rocket,
  SlidersHorizontal,
  Users,
  type LucideIcon,
} from 'lucide-react'
import { lazy, type ComponentType } from 'react'

export interface PageInfo {
  id: string
  path: string
  title: string
  lead: string
  icon: LucideIcon
  group: string
  filters: boolean
  fixed?: string
  view: ComponentType
}

/** All pages in menu order. `fixed` tells the reader which period a page without filters covers. */
export const PAGES: PageInfo[] = [
  {
    id: 'overview',
    path: '/',
    title: 'Executive Overview',
    lead: 'Results against last year and budget, and where to act first.',
    icon: LayoutDashboard,
    group: 'Performance',
    filters: true,
    view: lazy(() => import('./pages/Overview')),
  },
  {
    id: 'sales',
    path: '/sales',
    title: 'Sales Analytics',
    lead: 'Sales by month, region, state, channel and product, with drill-down.',
    icon: BarChart3,
    group: 'Performance',
    filters: true,
    view: lazy(() => import('./pages/Sales')),
  },
  {
    id: 'products',
    path: '/products',
    title: 'Product Portfolio',
    lead: 'Which of the 50 products earn money, grow, or need attention.',
    icon: Boxes,
    group: 'Performance',
    filters: true,
    view: lazy(() => import('./pages/Products')),
  },
  {
    id: 'pricing',
    path: '/pricing',
    title: 'Pricing Simulator',
    lead: 'Change prices, discounts, rebates and costs and see the yearly result at once.',
    icon: SlidersHorizontal,
    group: 'Price and profit',
    filters: false,
    fixed: 'Base: last 12 months, all products and customers',
    view: lazy(() => import('./pages/Pricing')),
  },
  {
    id: 'profitability',
    path: '/profitability',
    title: 'Profitability Analysis',
    lead: 'Where the money goes between list price and contribution, and what changed.',
    icon: BadgeDollarSign,
    group: 'Price and profit',
    filters: true,
    view: lazy(() => import('./pages/Profitability')),
  },
  {
    id: 'customers',
    path: '/customers',
    title: 'Customer and Distributor Analytics',
    lead: 'Who buys, who earns us money, and who receives more discount than agreed.',
    icon: Users,
    group: 'Price and profit',
    filters: true,
    view: lazy(() => import('./pages/Customers')),
  },
  {
    id: 'market',
    path: '/market',
    title: 'Market Intelligence',
    lead: 'Public construction data, competitor specifications and shelf prices.',
    icon: Map,
    group: 'Market and growth',
    filters: false,
    fixed: 'Public data up to the latest release; own sales: last 12 months',
    view: lazy(() => import('./pages/Market')),
  },
  {
    id: 'forecast',
    path: '/forecast',
    title: 'Demand Forecasting',
    lead: 'Expected units for the next 12 months, how reliable they are, and what to order.',
    icon: LineChart,
    group: 'Market and growth',
    filters: false,
    fixed: 'Forecast: next 12 months, all regions and channels',
    view: lazy(() => import('./pages/Forecast')),
  },
  {
    id: 'campaigns',
    path: '/campaigns',
    title: 'Marketing Campaigns',
    lead: 'Which campaign types brought in more profit than they cost.',
    icon: Megaphone,
    group: 'Market and growth',
    filters: false,
    fixed: 'All campaigns since 2021',
    view: lazy(() => import('./pages/Campaigns')),
  },
  {
    id: 'commercialization',
    path: '/commercialization',
    title: 'Product Commercialization',
    lead: 'Business case and launch plan for WeatherIQ EcoShield, a hypothetical wrap with recycled content.',
    icon: Rocket,
    group: 'Market and growth',
    filters: false,
    fixed: 'Plan: 2027 to 2032',
    view: lazy(() => import('./pages/Commercialization')),
  },
  {
    id: 'product-data',
    path: '/product-data',
    title: 'Product Data Quality',
    lead: 'Errors in product listings across five systems, and their correction.',
    icon: ClipboardCheck,
    group: 'Operations',
    filters: false,
    fixed: 'Current state of all listings',
    view: lazy(() => import('./pages/ProductData')),
  },
  {
    id: 'assistant',
    path: '/assistant',
    title: 'AI Business Assistant',
    lead: 'Ask in plain language. Every number comes from a checked database query.',
    icon: Bot,
    group: 'Operations',
    filters: true,
    view: lazy(() => import('./pages/Assistant')),
  },
  {
    id: 'reports',
    path: '/reports',
    title: 'Reports and Automation',
    lead: 'Downloads, automatic monthly report, unusual movements, data sources and checks.',
    icon: FileText,
    group: 'Operations',
    filters: true,
    view: lazy(() => import('./pages/Reports')),
  },
]
export const pagePath = (id: string) => PAGES.find((p) => p.id === id.replace('_', '-'))?.path ?? '/'
export const pageTitle = (id: string) => PAGES.find((p) => p.id === id.replace('_', '-'))?.title ?? id
