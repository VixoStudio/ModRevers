package dev.spawnericons.mixin;

import dev.spawnericons.SpawnerOverlay;
import net.minecraft.client.font.TextRenderer;
import net.minecraft.client.gui.DrawContext;
import net.minecraft.item.ItemStack;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(DrawContext.class)
public abstract class GuiGraphicsMixin {
   @Inject(method = "drawStackOverlay(Lnet/minecraft/TextRenderer;Lnet/minecraft/ItemStack;IILjava/lang/String;)V", at = @At("HEAD"))
   private void spawnericons$drawSpawnerIcon(TextRenderer font, ItemStack stack, int x, int y, String countText, CallbackInfo ci) {
      SpawnerOverlay.render((DrawContext)this, stack, x, y);
   }
}
