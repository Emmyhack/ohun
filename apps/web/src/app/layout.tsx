import type {Metadata} from 'next';
import './globals.css';
import {PRODUCT_NAME} from '@/lib/product';
import {ThemeRoot} from './theme-root';

export const metadata: Metadata = {
  title: PRODUCT_NAME,
  description: 'Voiceovers in your own voice.',
};

export default function RootLayout({children}: LayoutProps<'/'>) {
  return (
    <html lang="en">
      <body>
        <ThemeRoot>{children}</ThemeRoot>
      </body>
    </html>
  );
}
