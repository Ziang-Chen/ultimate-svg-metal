"""Experimental sequence-major KV storage for a single-image Q8 benchmark."""
import mlx.core as mx
from mlx_vlm.models.cache import KVCache


class SequenceKV(KVCache):
    """Store consecutive token positions together and expose the original attention view."""

    @property
    def keys(self):
        return None if self._keys is None else self._keys.swapaxes(1, 2)

    @keys.setter
    def keys(self, value):
        self._keys = None if value is None else mx.contiguous(value.swapaxes(1, 2))

    @property
    def values(self):
        return None if self._values is None else self._values.swapaxes(1, 2)

    @values.setter
    def values(self, value):
        self._values = None if value is None else mx.contiguous(value.swapaxes(1, 2))

    def update_and_fetch(self, keys, values):
        start = self.offset
        end = start + keys.shape[2]

        def append(storage, incoming):
            data = incoming.swapaxes(1, 2)
            batch, count, heads, width = data.shape
            if storage is None or end > storage.shape[1]:
                capacity = ((count + self.step - 1) // self.step) * self.step
                block = mx.zeros((batch, capacity, heads, width), dtype=data.dtype)
                storage = block if storage is None else mx.concatenate((storage[:, :start], block), axis=1)
            storage[:, start:end] = data
            return storage

        self._keys = append(self._keys, keys)
        self._values = append(self._values, values)
        self.offset = end
        return self._keys[:, :end].swapaxes(1, 2), self._values[:, :end].swapaxes(1, 2)


def greedy_tokens(model, canvas, max_tokens):
    """Keep one token in flight, as in the upstream unlimited-svg-mlx decoder."""
    lm = model.model.language_model
    caches = [SequenceKV() for _ in model.model.layers]
    for cache in caches:
        cache.step = 1024
    hidden = lm.model(model.input_ids, inputs_embeds=model._embed(canvas), cache=caches)
    token = model.greedy_head(hidden[:, -1])
    for index in range(max_tokens):
        if index + 1 < max_tokens:
            hidden = lm.model(token[:, None], cache=caches)
            following = model.greedy_head(hidden[:, -1])
            mx.async_eval(following)
        value = token.item()
        yield value
        if value == model.eos or index + 1 == max_tokens:
            return
        token = following
