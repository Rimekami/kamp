package com.sinavhaftasi.lock.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

object CampColors {
    val BgMain = Color(0xFF0D0E11)
    val BgCard = Color(0xFF16181E)
    val Border = Color(0xFF252830)
    val TextPrimary = Color(0xFFE4E6EB)
    val TextSecondary = Color(0xFF8B90A0)
    val Emerald = Color(0xFF2E8B57)
    val Crimson = Color(0xFFC0392B)
    val Amber = Color(0xFFD48806)
}

private val MatteGraphiteScheme = darkColorScheme(
    primary = CampColors.Emerald,
    onPrimary = Color.White,
    secondary = CampColors.Amber,
    error = CampColors.Crimson,
    background = CampColors.BgMain,
    onBackground = CampColors.TextPrimary,
    surface = CampColors.BgCard,
    onSurface = CampColors.TextPrimary,
    outline = CampColors.Border
)

@Composable
fun SinavHaftasiTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = MatteGraphiteScheme,
        content = content
    )
}
