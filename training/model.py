"""The network: a small MobileNet that marks faults on a grid of 40 x 30 cells of 8 pixels."""

import keras
import numpy as np
import tensorflow as tf
from keras import layers

from data import CLASSES, HEIGHT, WIDTH

STEP = 8
CELLS = (HEIGHT // STEP) * (WIDTH // STEP)


def block(x, channels, step=1):
    x = layers.DepthwiseConv2D(3, step, padding="same", use_bias=False)(x)
    x = layers.ReLU(6.0)(layers.BatchNormalization()(x))
    x = layers.Conv2D(channels, 1, use_bias=False)(x)
    return layers.ReLU(6.0)(layers.BatchNormalization()(x))


def backbone(pretrained):
    """MobileNet v1 with a quarter of the channels.

    It is the network of keras.applications, whose weights it takes over. That one enlarges a picture in a
    separate step before each reduction, which would not fit in the RAM of the STM32H7. 'same' padding gives
    the same numbers without that step.
    """
    image = keras.Input((HEIGHT, WIDTH, 3), name="image")
    x = layers.Conv2D(8, 3, 2, padding="same", use_bias=False)(image)
    x = layers.ReLU(6.0)(layers.BatchNormalization()(x))
    taps = []
    for channels, step in ((16, 1), (32, 2), (32, 1), (64, 2), (64, 1), (128, 2), (128, 1), (128, 1), (128, 1),
                           (128, 1), (128, 1), (256, 2), (256, 1)):
        x = block(x, channels, step)
        taps.append(x)
    model = keras.Model(image, [taps[4], taps[10], taps[12]])
    if pretrained:
        model.set_weights(keras.applications.MobileNet(input_shape=(224, 224, 3), alpha=0.25,
                                                       include_top=False).get_weights())
    return model


def build(pretrained=True):
    base = backbone(pretrained)
    fine, middle, coarse = base.outputs
    x = layers.UpSampling2D(2)(block(coarse, 96))[:, :HEIGHT // 16]
    x = block(layers.Concatenate()([x, middle]), 96)
    x = block(layers.Concatenate()([layers.UpSampling2D(2)(x), fine]), 64)
    x = layers.Dropout(0.2)(block(x, 64))
    scores = layers.Conv2D(len(CLASSES), 1, bias_initializer=keras.initializers.Constant(-4.6), name="logits")(x)
    boxes = layers.Conv2D(4, 1, name="raw_boxes")(x)
    return keras.Model(base.input, [scores, boxes])


class Double(layers.Layer):
    """UpSampling2D(2) as one operation that TensorFlow Lite Micro has."""

    def call(self, x):
        return tf.raw_ops.ResizeNearestNeighbor(images=x, size=[2 * x.shape[1], 2 * x.shape[2]])


class Rows(layers.Layer):
    """[height][width][values] to [values][cells]."""

    def call(self, x):
        return tf.transpose(tf.reshape(x, (-1, CELLS, x.shape[3])), (0, 2, 1))


def with_outputs(model, fixed=False):
    """Adds what cfd_postprocess() expects: boxes in pixels [4][cells] and probabilities [classes][cells].

    'fixed' gives the network for the chip, for exactly one picture.
    """
    if fixed:
        model = keras.models.clone_model(
            model, input_tensors=keras.Input(batch_shape=(1, HEIGHT, WIDTH, 3), name="picture"),
            clone_function=lambda layer: Double(name=layer.name) if isinstance(layer, layers.UpSampling2D)
            else layer)
    logits, raw = model.outputs
    y, x = np.mgrid[0:HEIGHT // STEP, 0:WIDTH // STEP]
    offset = np.zeros((1, HEIGHT // STEP, WIDTH // STEP, 4), np.float32)
    offset[0, :, :, 0], offset[0, :, :, 1] = (x + 0.5) * STEP, (y + 0.5) * STEP
    boxes = layers.ReLU(name="not_negative")(raw * STEP + offset)
    return keras.Model(model.input, [Rows()(boxes), Rows()(layers.Activation("sigmoid", name="probability")(logits))])
