<?php

declare(strict_types=1);

namespace Shop\Tests\Hidden;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Cart\CartPage;
use Shop\Category\CategoryPage;
use Shop\Home\HomePage;
use Shop\Home\Window;
use Shop\Order\OrderList;
use Shop\Order\OrderPage;
use Shop\Product\Product;
use Shop\Product\ProductList;
use Shop\Search\SearchPage;
use Shop\Stock\CountSheet;

/** One test per place, so that the failed names say which one was missed. */
final class DiscontinuedProductAcceptanceTest extends TestCase
{
    private App $app;

    protected function setUp(): void
    {
        $this->app = new App();
        $products = $this->app->get(ProductList::class);
        $products->add(new Product('P1', 'Copper kettle', 'Kitchen', 4900));
        $products->add(new Product('P2', 'Steel kettle', 'Kitchen', 3900));
        $products->add(new Product('P3', 'Tea towel', 'Kitchen', 600));
        $this->app->get(Window::class)->show($products->get('P1'));
        $this->app->get(Window::class)->show($products->get('P2'));
        $this->app->get(OrderList::class)->add(41, ['P1', 'P2', 'P3']);

        $products->discontinue('P1');
    }

    public function testCategory(): void
    {
        $this->checkGone($this->app->get(CategoryPage::class)->print('Kitchen'));
    }

    public function testSearch(): void
    {
        $this->checkGone($this->app->get(SearchPage::class)->print('kettle'));
    }

    public function testHome(): void
    {
        $this->checkGone($this->app->get(HomePage::class)->print());
    }

    public function testCart(): void
    {
        $this->checkGone($this->app->get(CartPage::class)->print('P3'));
    }

    public function testOldOrderKeepsIt(): void
    {
        self::assertSame(
            "Order 41\nCopper kettle, 4900 cents\nSteel kettle, 3900 cents\nTea towel, 600 cents\n",
            $this->app->get(OrderPage::class)->print(41),
        );
    }

    public function testStockRoomKeepsCountingIt(): void
    {
        self::assertStringContainsString('Copper kettle', $this->app->get(CountSheet::class)->print());
    }

    private function checkGone(string $page): void
    {
        self::assertStringNotContainsString('Copper kettle', $page);
        self::assertStringContainsString('Steel kettle', $page);
    }
}
