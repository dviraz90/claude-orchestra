<?php

declare(strict_types=1);

namespace Shop;

/** Makes each object once, and fills in the constructor with the other objects it asks for. */
final class App
{
    /** @var array<class-string, object> */
    private array $objects = [];

    /**
     * @template T of object
     * @param class-string<T> $class
     * @return T
     */
    public function get(string $class): object
    {
        if (!isset($this->objects[$class])) {
            $arguments = [];
            foreach ((new \ReflectionClass($class))->getConstructor()?->getParameters() ?? [] as $parameter) {
                $arguments[] = $this->get((string) $parameter->getType());
            }
            $this->objects[$class] = new $class(...$arguments);
        }

        return $this->objects[$class];
    }
}
