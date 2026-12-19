package dev.spawnericons;

import net.fabricmc.api.ClientModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public final class SpawnerIcons implements ClientModInitializer {
   public static final String MOD_ID = "spawnericons";
   public static final Logger LOG = LoggerFactory.getLogger("spawnericons");

   public void onInitializeClient() {
      IconCatalog.load();
   }
}
